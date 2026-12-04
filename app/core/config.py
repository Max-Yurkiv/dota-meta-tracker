import os
from dotenv import load_dotenv

load_dotenv(override=True)

class Settings:
    PROJECT_NAME: str = "Dota 2 Meta Tracker"
    OPENDOTA_BASE_URL: str = "https://api.opendota.com/api"
    OPENDOTA_CDN_URL: str = "https://cdn.cloudflare.steamstatic.com"
    STEAM_ID_64_BASE: int = 76561197960265728

    STRATZ_API_URL: str = "https://api.stratz.com/graphql"
    STRATZ_API_TOKEN: str = os.getenv("STRATZ_API_TOKEN", "")

    REDIS_URL: str = "redis://localhost:6379/0"
    PLAYER_CACHE_TTL: int = 900       
    HERO_STATS_CACHE_TTL: int = 3600  
    
settings = Settings()