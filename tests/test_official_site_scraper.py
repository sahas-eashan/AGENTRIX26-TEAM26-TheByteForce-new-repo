import pytest

from tourist_companion_ai.tools.official_site_scraper import (
    extract_image_url,
    extract_menu_prices,
    is_public_ip,
    validate_public_https_url,
)


def test_ip_safety_classification() -> None:
    assert is_public_ip("8.8.8.8")
    assert not is_public_ip("127.0.0.1")
    assert not is_public_ip("10.0.0.1")
    assert not is_public_ip("169.254.169.254")


def test_scraper_rejects_non_https_and_private_targets() -> None:
    with pytest.raises(ValueError, match="HTTPS"):
        validate_public_https_url("http://example.com/menu")
    with pytest.raises(ValueError, match="public IP"):
        validate_public_https_url("https://127.0.0.1/menu")


def test_extracts_official_open_graph_image() -> None:
    html = '<html><head><meta property="og:image" content="/images/hotel.jpg"></head></html>'
    assert extract_image_url(html, "https://hotel.example/stay") == (
        "https://hotel.example/images/hotel.jpg"
    )


def test_extracts_only_matching_currency_menu_prices() -> None:
    html = """
    <script type="application/ld+json">
    {
      "@type": "Menu",
      "hasMenuSection": {
        "@type": "MenuSection",
        "hasMenuItem": [
          {"@type": "MenuItem", "name": "Rice and curry",
           "offers": {"@type": "Offer", "price": "1800.00", "priceCurrency": "LKR"}},
          {"@type": "MenuItem", "name": "Imported set",
           "offers": {"@type": "Offer", "price": "20.00", "priceCurrency": "USD"}}
        ]
      }
    }
    </script>
    """
    prices = extract_menu_prices(
        html,
        "https://restaurant.example/menu",
        provider_id="place-1",
        requested_currency="LKR",
    )
    assert [(item.item_name, str(item.price), item.currency) for item in prices] == [
        ("Rice and curry", "1800.00", "LKR")
    ]


def test_extracts_explicit_visible_microdata_price() -> None:
    html = """
    <article itemscope itemtype="https://schema.org/MenuItem">
      <span itemprop="name">Hoppers</span>
      <span itemprop="price" content="950.00">LKR 950</span>
      <meta itemprop="priceCurrency" content="LKR">
    </article>
    """
    prices = extract_menu_prices(
        html,
        "https://restaurant.example/menu",
        provider_id="place-2",
        requested_currency="LKR",
    )
    assert len(prices) == 1
    assert prices[0].item_name == "Hoppers"
    assert str(prices[0].price) == "950.00"
