from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")
    DEBUG: bool = True
    POSTGRES_HOST: str = "localhost"
    POSTGRES_USER: str = "postgres"
    POSTGRES_DB: str = "journal"
    POSTGRES_PASSWORD: str = "postgres"
    POSTGRES_PORT: int = 5432
    ALLOWED_HOSTS: str = "*"
    CSRF_TRUSTED_ORIGINS: str = "http://127.0.0.1:8000"
    SECRET_KEY: str = "STRONG_KEY"

    # discord bot
    DISCORD_BOT_TOKEN: str = ""
    ABSENCES_ALLOWED_PER_MONTH: int = 2
    # comma separated weekdays that are off (0=Monday ... 6=Sunday)
    WEEKLY_OFF_DAYS: str = "5,6"
    CHECK_IN_DISCORD_CHANNEL_ID: int = 0
    ABSENCE_DISCORD_CHANNEL_ID: int = 0
    JOURNAL_DISCORD_CHANNEL_ID: int = 0
    HOLIDAY_DISCORD_CHANNEL_ID: int = 0
    SUMMARY_DISCORD_CHANNEL_ID: int = 0

    @property
    def weekly_off_days(self) -> set[int]:
        return {int(d) for d in self.WEEKLY_OFF_DAYS.split(",") if d.strip()}


ENV = Environment()
