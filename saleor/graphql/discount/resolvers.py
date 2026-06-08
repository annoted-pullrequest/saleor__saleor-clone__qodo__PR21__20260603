from django.db.models import Count, Exists, OuterRef, Q, QuerySet, Sum
from django.utils import timezone

from ...channel.models import Channel
from ...discount import models
from ..core.context import (
    ChannelContext,
    ChannelQsContext,
    get_database_connection_name,
)
from .filters import (
    filter_sale_search,
    filter_voucher_search,
    filter_voucher_usage_summary,
)


def resolve_voucher(info, id, channel):
    sale = (
        models.Voucher.objects.using(get_database_connection_name(info.context))
        .filter(id=id)
        .first()
    )
    return ChannelContext(node=sale, channel_slug=channel) if sale else None


def resolve_vouchers(info, channel_slug, **kwargs) -> ChannelQsContext:
    qs = models.Voucher.objects.using(get_database_connection_name(info.context)).all()
    if channel_slug:
        qs = qs.filter(channel_listings__channel__slug=channel_slug)

    # DEPRECATED: remove filtering by `query` argument when it's removed from the schema
    if query := kwargs.get("query"):
        qs = filter_voucher_search(qs, None, query)

    return ChannelQsContext(qs=qs, channel_slug=channel_slug)


def resolve_voucher_usage_summary(info, channel_slug=None, filter=None):
    connection_name = get_database_connection_name(info.context)
    qs = models.Voucher.objects.using(connection_name).all()

    if channel_slug:
        qs = qs.filter(channel_listings__channel__slug=channel_slug)

    qs = filter_voucher_usage_summary(qs, filter)
    now = timezone.now()
    totals = qs.aggregate(
        total_count=Count("id"),
        active_count=Count(
            "id",
            filter=Q(start_date__lte=now)
            & (Q(end_date__isnull=True) | Q(end_date__gte=now)),
        ),
        expired_count=Count("id", filter=Q(end_date__lte=now)),
        single_use_count=Count("id", filter=Q(single_use=True)),
        limited_count=Count("id", filter=Q(usage_limit__isnull=False)),
        code_count=Count("codes"),
        used_count=Sum("codes__used"),
        remaining_uses=Sum("usage_limit") - Sum("codes__used"),
    )

    return {
        "total_count": totals["total_count"] or 0,
        "active_count": totals["active_count"] or 0,
        "expired_count": totals["expired_count"] or 0,
        "single_use_count": totals["single_use_count"] or 0,
        "limited_count": totals["limited_count"] or 0,
        "code_count": totals["code_count"] or 0,
        "used_count": totals["used_count"] or 0,
        "remaining_uses": totals["remaining_uses"] or 0,
        "channel_slug": channel_slug,
    }


def resolve_sale(info, id, channel):
    promotion = (
        models.Promotion.objects.using(get_database_connection_name(info.context))
        .filter(old_sale_id=id)
        .first()
    )
    return ChannelContext(node=promotion, channel_slug=channel) if promotion else None


def resolve_sales(info, channel_slug, **kwargs) -> ChannelQsContext:
    connection_name = get_database_connection_name(info.context)
    qs = models.Promotion.objects.using(connection_name).filter(
        old_sale_id__isnull=False
    )
    if channel_slug:
        channel = Channel.objects.using(connection_name).filter(slug=channel_slug)
        rule_channel = models.PromotionRule.channels.through.objects.using(
            connection_name
        ).filter(channel__in=channel)
        rules = models.PromotionRule.objects.using(connection_name).filter(
            Exists(rule_channel.filter(promotionrule_id=OuterRef("id")))
        )
        qs = qs.filter(Exists(rules.filter(promotion_id=OuterRef("pk"))))

    # DEPRECATED: remove filtering by `query` argument when it's removed from the schema
    if query := kwargs.get("query"):
        qs = filter_sale_search(qs, None, query)

    return ChannelQsContext(qs=qs, channel_slug=channel_slug)


def resolve_promotion(info, id):
    return (
        models.Promotion.objects.using(get_database_connection_name(info.context))
        .filter(id=id)
        .first()
    )


def resolve_promotions(info) -> QuerySet:
    return models.Promotion.objects.using(
        get_database_connection_name(info.context)
    ).all()
