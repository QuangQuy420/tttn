"""Token statistics for the admin page (`GET /admin/usage`, `GET /admin/usage/users`)."""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import Depends

from app.core.config import Settings, get_settings
from app.core.errors import ChatError
from app.repositories.chat_repository import TIME_ZONE, IChatRepository, get_chat_repository
from app.schemas.chat import UsageDayDto, UsageDto, UsageTotalsDto, UsageUsersDto, UserUsageDto

DEFAULT_DAYS = 30
MAX_DAYS = 90
MAX_USERS = 100


class UsageService:
    def __init__(self, settings: Settings, repository: IChatRepository) -> None:
        self._settings = settings
        self._repository = repository

    async def usage(self, date_from: date | None, date_to: date | None) -> UsageDto:
        zone = ZoneInfo(TIME_ZONE)
        end = date_to or datetime.now(zone).date()
        start = date_from or end - timedelta(days=DEFAULT_DAYS - 1)
        if start > end:
            raise ChatError(400, "BAD_REQUEST", "Ngày bắt đầu phải trước ngày kết thúc.")
        if (end - start).days >= MAX_DAYS:
            raise ChatError(400, "BAD_REQUEST", f"Chỉ xem được tối đa {MAX_DAYS} ngày.")

        rows = await self._repository.usage_by_day(
            datetime.combine(start, time.min, zone),
            datetime.combine(end + timedelta(days=1), time.min, zone),
        )
        by_day = {
            row.day: UsageDayDto(
                date=row.day,
                questions=row.questions,
                blocked=row.blocked,
                errors=row.errors,
                geminiCalls=row.gemini_calls,
                inputTokens=row.input_tokens,
                outputTokens=row.output_tokens,
            )
            for row in rows
        }
        days = [
            by_day.get(day, UsageDayDto(date=day))
            for day in (start + timedelta(days=i) for i in range((end - start).days + 1))
        ]
        totals = UsageTotalsDto(
            **{name: sum(getattr(day, name) for day in days) for name in UsageTotalsDto.model_fields}
        )
        settings = self._settings
        cost = (
            totals.inputTokens * settings.PRICE_INPUT_USD_PER_1M
            + totals.outputTokens * settings.PRICE_OUTPUT_USD_PER_1M
        ) / 1_000_000
        return UsageDto(
            from_=start,
            to=end,
            model=settings.GEMINI_MODEL,
            configured=bool(settings.GEMINI_API_KEY.get_secret_value().strip()),
            totals=totals,
            estimatedCostUsd=round(cost, 6),
            priceInputUsdPer1M=settings.PRICE_INPUT_USD_PER_1M,
            priceOutputUsdPer1M=settings.PRICE_OUTPUT_USD_PER_1M,
            days=days,
        )

    async def usage_by_user(self, day: date) -> UsageUsersDto:
        zone = ZoneInfo(TIME_ZONE)
        rows = await self._repository.usage_by_user(
            datetime.combine(day, time.min, zone),
            datetime.combine(day + timedelta(days=1), time.min, zone),
            MAX_USERS,
        )
        return UsageUsersDto(
            date=day,
            users=[
                UserUsageDto(
                    userId=row.user_id,
                    questions=row.questions,
                    blocked=row.blocked,
                    errors=row.errors,
                    geminiCalls=row.gemini_calls,
                    inputTokens=row.input_tokens,
                    outputTokens=row.output_tokens,
                )
                for row in rows
            ],
        )


def get_usage_service(
    settings: Settings = Depends(get_settings),
    repository: IChatRepository = Depends(get_chat_repository),
) -> UsageService:
    return UsageService(settings, repository)
