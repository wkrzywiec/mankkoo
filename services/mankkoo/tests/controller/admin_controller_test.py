from datetime import date

import mankkoo.data_for_test as td
import mankkoo.event_store as es
import mankkoo.views as views


def test_all_views_are_returned(test_client):
    # WHEN
    response = test_client.get("/api/admin/views")

    # THEN
    assert response.status_code == 200

    payload = response.get_json()
    assert "views" in payload
    assert len(payload["views"]) == 7
    assert views.main_indicators_key in payload["views"]
    assert views.current_savings_distribution_key in payload["views"]
    assert views.total_history_per_day_key in payload["views"]
    assert views.investment_indicators_key in payload["views"]
    assert views.investment_types_distribution_key in payload["views"]
    assert views.investment_wallets_distribution_key in payload["views"]
    assert views.investment_types_distribution_per_wallet_key in payload["views"]


def test_specific_view_is_loaded(test_client):
    # GIVEN
    view_name = views.main_indicators_key

    # WHEN
    response = test_client.get(f"/api/admin/views/{view_name}")

    # THEN
    assert response.status_code == 200

    payload = response.get_json()
    assert payload is not None
    assert isinstance(payload, dict)


def test_distributions_of_a_wallet_with_only_sold_out_investments(test_client):
    # GIVEN
    sold_out = td.investment_events(
        [
            {"date": "01-01-2021", "operation": 100},
            {"date": "02-01-2021", "operation": -100},
        ],
        wallet="Sold Out",
    )
    es.create([sold_out["stream"]])
    es.store(sold_out["events"])
    views.update_views(date(2021, 1, 1))

    # WHEN
    def data_of(view_name):
        return test_client.get(f"/api/admin/views/{view_name}").get_json()["data"]

    # THEN no share can be taken of a whole worth zero
    assert data_of(views.investment_types_distribution_per_wallet_key) == [
        {"wallet": "Sold Out", "type": "Treasury Bonds", "total": 0, "percentage": 0}
    ]
    assert data_of(views.investment_types_distribution_key) == [
        {"type": "Treasury Bonds", "total": 0, "percentage": 0}
    ]
    assert data_of(views.investment_wallets_distribution_key) == [
        {"wallet": "Sold Out", "total": 0, "percentage": 0}
    ]
