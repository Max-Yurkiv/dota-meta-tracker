import json
import httpx
from fastapi import HTTPException
from redis.exceptions import RedisError

from app.core.config import settings
from app.core.redis import redis_client
from app.schemas.meta import (
    HeroRecommendation,
    MetaRecommendationsResponse,
    PlayerRole,
)
from app.services.opendota import opendota_service

STRATZ_POSITIONS: dict[PlayerRole, str] = {
    PlayerRole.pos1: "POSITION_1",
    PlayerRole.pos2: "POSITION_2",
    PlayerRole.pos3: "POSITION_3",
    PlayerRole.pos4: "POSITION_4",
    PlayerRole.pos5: "POSITION_5",
}


STRATZ_BRACKETS: dict[int, str] = {
    1: "HERALD",
    2: "GUARDIAN",
    3: "CRUSADER",
    4: "ARCHON",
    5: "LEGEND",
    6: "ANCIENT",
    7: "DIVINE",
    8: "IMMORTAL",
}

STRATZ_META_QUERY = """
query ($bracket: RankBracket!, $position: MatchPlayerPositionType!) {
  heroStats {
    winWeek(take: 1, bracketIds: [$bracket], positionIds: [$position]) {
      heroId
      matchCount
      winCount
    }
  }
  constants {
    heroes {
      id
      displayName
      shortName
    }
  }
}
"""


class MetaService:
    async def fetch_stratz_meta(self, bracket: int, role: PlayerRole) -> dict:
        cache_key = f"meta:stratz:{bracket}:{role.value}"

        try:
            cached = await redis_client.get(cache_key)
            if cached:
                return json.loads(cached)
        except RedisError:
            pass

        if not settings.STRATZ_API_TOKEN:
            raise HTTPException(
                status_code=500,
                detail="STRATZ_API_TOKEN is not configured",
            )

        headers = {
            "Authorization": f"Bearer {settings.STRATZ_API_TOKEN}",
            "User-Agent": "STRATZ_API",
            "Content-Type": "application/json",
        }
        payload = {
            "query": STRATZ_META_QUERY,
            "variables": {
                "bracket": STRATZ_BRACKETS[bracket],
                "position": STRATZ_POSITIONS[role],
            },
        }

        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                settings.STRATZ_API_URL,
                json=payload,
                headers=headers,
            )

        if response.status_code != 200:
            raise HTTPException(
                status_code=502,
                detail=f"STRATZ API error (status {response.status_code})",
            )

        data = response.json()
        if "errors" in data:
            raise HTTPException(
                status_code=502,
                detail=f"STRATZ GraphQL error: {data['errors'][0].get('message')}",
            )

        result_data = data["data"]

        try:
            await redis_client.setex(
                cache_key,
                settings.HERO_STATS_CACHE_TTL,
                json.dumps(result_data),
            )
        except RedisError:
            pass

        return result_data

    async def get_recommendations(
        self,
        steam_id: int,
        role: PlayerRole,
        limit: int = 5,
    ) -> MetaRecommendationsResponse:
        player = await opendota_service.get_player_profile(steam_id)
        bracket = (player.rank_tier // 10) if player.rank_tier else 4
        bracket = max(1, min(8, bracket))

        stratz_data = await self.fetch_stratz_meta(bracket, role)

        heroes_map = {
            h["id"]: h for h in stratz_data["constants"]["heroes"]
        }
        win_week = stratz_data["heroStats"]["winWeek"]

        recommendations: list[HeroRecommendation] = []
        for entry in win_week:
            picks = entry.get("matchCount", 0)
            wins = entry.get("winCount", 0)

            if picks < 200:
                continue

            hero_info = heroes_map.get(entry["heroId"])
            if not hero_info:
                continue

            short_name = hero_info["shortName"]
            winrate = round((wins / picks) * 100, 2)

            recommendations.append(
                HeroRecommendation(
                    hero_id=entry["heroId"],
                    name=hero_info["displayName"],
                    image=f"{settings.OPENDOTA_CDN_URL}/apps/dota2/images/dota_react/heroes/{short_name}.png",
                    picks=picks,
                    wins=wins,
                    winrate=winrate,
                )
            )

        recommendations.sort(key=lambda h: h.winrate, reverse=True)

        return MetaRecommendationsResponse(
            account_id=player.account_id,
            rank_name=player.rank_name,
            rank_bracket=bracket,
            role=role,
            heroes=recommendations[:limit],
        )


meta_service = MetaService()