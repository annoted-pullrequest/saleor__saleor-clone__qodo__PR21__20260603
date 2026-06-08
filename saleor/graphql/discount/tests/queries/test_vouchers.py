from unittest.mock import ANY

from .....discount.models import VoucherCode
from ....tests.utils import get_graphql_content

VOUCHERS_QUERY = """
    query vouchers {
        vouchers(first: 1) {
            edges {
                node {
                    type
                    name
                    code
                    usageLimit
                    used
                    startDate
                    discountValueType
                    applyOncePerCustomer
                    products(first: 1) {
                        edges {
                            node {
                                name
                            }
                        }
                    }
                    countries {
                        code
                        country
                    }
                    channelListings {
                        id
                        channel {
                            slug
                        }
                        discountValue
                        currency
                    }
                }
            }
        }
    }
"""

VOUCHER_USAGE_SUMMARY_QUERY = """
    query VoucherUsageSummary(
        $channel: String
        $filter: VoucherUsageSummaryFilterInput
    ) {
        voucherUsageSummary(channel: $channel, filter: $filter) {
            totalCount
            activeCount
            expiredCount
            singleUseCount
            limitedCount
            codeCount
            usedCount
            remainingUses
            channelSlug
        }
    }
"""


def test_voucher_query(
    staff_api_client,
    voucher,
    product,
    permission_manage_discounts,
    permission_manage_products,
):
    query = VOUCHERS_QUERY
    voucher.products.add(product)
    code = voucher.codes.first()
    response = staff_api_client.post_graphql(
        query, permissions=[permission_manage_discounts, permission_manage_products]
    )

    content = get_graphql_content(response)
    data = content["data"]["vouchers"]["edges"][0]["node"]

    assert data["type"] == voucher.type.upper()
    assert data["name"] == voucher.name
    assert data["code"] == code.code
    assert data["usageLimit"] == voucher.usage_limit
    assert data["products"]["edges"][0]["node"]["name"] == product.name

    assert data["applyOncePerCustomer"] == voucher.apply_once_per_customer
    assert data["used"] == code.used
    assert data["startDate"] == voucher.start_date.isoformat()
    assert data["discountValueType"] == voucher.discount_value_type.upper()
    assert data["countries"] == [
        {"country": country.name, "code": country.code} for country in voucher.countries
    ]
    channel_listing = voucher.channel_listings.first()
    assert {
        "id": ANY,
        "channel": {"slug": channel_listing.channel.slug},
        "discountValue": channel_listing.discount_value,
        "currency": channel_listing.channel.currency_code,
    } in data["channelListings"]


def test_voucher_query_no_codes(
    staff_api_client,
    voucher,
    product,
    permission_manage_discounts,
    permission_manage_products,
):
    query = VOUCHERS_QUERY
    voucher.products.add(product)
    voucher.codes.all().delete()
    # This simulates edge case when we don't have any codes assigned to voucher
    assert len(voucher.codes.all()) == 0

    response = staff_api_client.post_graphql(
        query, permissions=[permission_manage_discounts, permission_manage_products]
    )

    content = get_graphql_content(response)
    data = content["data"]["vouchers"]["edges"][0]["node"]

    assert data["type"] == voucher.type.upper()
    assert data["name"] == voucher.name
    assert data["code"] is None
    # check if used function is calculated properly even if we don't have code assigned
    # to voucher
    assert data["used"] == 0
    assert data["usageLimit"] == voucher.usage_limit
    assert data["products"]["edges"][0]["node"]["name"] == product.name


def test_voucher_query_with_channel_slug(
    staff_api_client,
    voucher_with_many_channels_and_countries,
    permission_manage_discounts,
    channel_USD,
    product,
):
    voucher = voucher_with_many_channels_and_countries
    voucher.products.add(product)
    code = voucher.codes.first()

    query = VOUCHERS_QUERY
    variables = {"channel": channel_USD.slug}

    response = staff_api_client.post_graphql(
        query, variables, permissions=[permission_manage_discounts]
    )
    content = get_graphql_content(response)
    data = content["data"]["vouchers"]["edges"][0]["node"]

    assert data["type"] == voucher.type.upper()
    assert data["name"] == voucher.name
    assert data["code"] == code.code
    assert data["products"]["edges"][0]["node"]["name"] == product.name
    assert data["usageLimit"] == voucher.usage_limit
    assert data["applyOncePerCustomer"] == voucher.apply_once_per_customer
    assert data["used"] == code.used
    assert data["startDate"] == voucher.start_date.isoformat()
    assert data["discountValueType"] == voucher.discount_value_type.upper()
    assert data["countries"] == [
        {"country": country.name, "code": country.code} for country in voucher.countries
    ]
    assert len(data["channelListings"]) == 2
    for channel_listing in voucher.channel_listings.all():
        assert {
            "id": ANY,
            "channel": {"slug": channel_listing.channel.slug},
            "discountValue": channel_listing.discount_value,
            "currency": channel_listing.channel.currency_code,
        } in data["channelListings"]


def test_vouchers_query_with_channel_slug(
    staff_api_client,
    voucher_percentage,
    voucher_with_many_channels,
    permission_manage_discounts,
    channel_PLN,
    product,
):
    query = """
    query vouchers($channel: String) {
        vouchers(first: 2, channel: $channel) {
            edges {
                node {
                    name
                }
            }
        }
    }
    """
    variables = {"channel": channel_PLN.slug}

    response = staff_api_client.post_graphql(
        query, variables, permissions=[permission_manage_discounts]
    )
    content = get_graphql_content(response)
    assert len(content["data"]["vouchers"]["edges"]) == 1


def test_vouchers_query(
    staff_api_client,
    voucher_percentage,
    voucher_with_many_channels,
    permission_manage_discounts,
    channel_PLN,
    product,
):
    query = """
    query vouchers {
        vouchers(first: 2) {
            edges {
                node {
                    name
                }
            }
        }
    }
    """

    response = staff_api_client.post_graphql(
        query, permissions=[permission_manage_discounts]
    )
    content = get_graphql_content(response)
    assert len(content["data"]["vouchers"]["edges"]) == 2


def test_voucher_usage_summary_by_staff(
    staff_api_client,
    voucher_multiple_use,
    voucher_percentage,
    permission_manage_discounts,
    channel_USD,
):
    # given
    query = VOUCHER_USAGE_SUMMARY_QUERY
    variables = {"channel": channel_USD.slug}
    voucher_percentage.usage_limit = 10
    voucher_percentage.save(update_fields=["usage_limit"])
    percentage_code = voucher_percentage.codes.first()
    percentage_code.used = 2
    percentage_code.save(update_fields=["used"])

    # when
    response = staff_api_client.post_graphql(
        query, variables, permissions=[permission_manage_discounts]
    )

    # then
    content = get_graphql_content(response)
    data = content["data"]["voucherUsageSummary"]
    assert data["totalCount"] == 2
    assert data["activeCount"] == 2
    assert data["expiredCount"] == 0
    assert data["singleUseCount"] == 0
    assert data["limitedCount"] == 2
    assert data["codeCount"] == 6
    assert data["usedCount"] == 7
    assert data["remainingUses"] == 18
    assert data["channelSlug"] == channel_USD.slug


def test_voucher_usage_summary_filters_by_search(
    staff_api_client,
    voucher,
    voucher_percentage,
    permission_manage_discounts,
):
    # given
    query = VOUCHER_USAGE_SUMMARY_QUERY
    voucher.name = "Holiday"
    voucher.usage_limit = 20
    voucher.save(update_fields=["name", "usage_limit"])
    code = voucher.codes.first()
    code.used = 4
    code.save(update_fields=["used"])
    variables = {"filter": {"search": "hol"}}

    # when
    response = staff_api_client.post_graphql(
        query, variables, permissions=[permission_manage_discounts]
    )

    # then
    content = get_graphql_content(response)
    data = content["data"]["voucherUsageSummary"]
    assert data["totalCount"] == 1
    assert data["activeCount"] == 1
    assert data["limitedCount"] == 1
    assert data["codeCount"] == 1
    assert data["usedCount"] == 4
    assert data["remainingUses"] == 16
    assert data["channelSlug"] is None


def test_voucher_usage_summary_includes_inactive_codes(
    staff_api_client,
    voucher,
    permission_manage_discounts,
):
    # given
    query = VOUCHER_USAGE_SUMMARY_QUERY
    inactive_code = VoucherCode.objects.create(
        voucher=voucher, code="inactive-summary", used=3, is_active=False
    )
    voucher.usage_limit = 10
    voucher.save(update_fields=["usage_limit"])
    active_code = voucher.codes.exclude(pk=inactive_code.pk).first()
    active_code.used = 1
    active_code.save(update_fields=["used"])
    variables = {"filter": {"includeInactiveCodes": True}}

    # when
    response = staff_api_client.post_graphql(
        query, variables, permissions=[permission_manage_discounts]
    )

    # then
    content = get_graphql_content(response)
    data = content["data"]["voucherUsageSummary"]
    assert data["totalCount"] == 1
    assert data["codeCount"] == 2
    assert data["usedCount"] == 4
    assert data["remainingUses"] == 16


def test_voucher_usage_summary_requires_permission(staff_api_client, voucher):
    # given
    query = VOUCHER_USAGE_SUMMARY_QUERY

    # when
    response = staff_api_client.post_graphql(query)

    # then
    content = get_graphql_content(response, ignore_errors=True)
    assert len(content["errors"]) == 1
    assert content["data"]["voucherUsageSummary"] is None
