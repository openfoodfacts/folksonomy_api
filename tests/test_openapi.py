from folksonomy.api import app


def test_product_tag_openapi_describes_exact_and_hierarchy_responses():
    endpoint = app.openapi()["paths"]["/product/{product}/{k}"]["get"]
    schema = endpoint["responses"]["200"]["content"]["application/json"]["schema"]
    tag = {"$ref": "#/components/schemas/ProductTag"}
    assert tag in schema["anyOf"]
    assert {"type": "array", "items": tag} in schema["anyOf"]


def test_properties_openapi_describes_summary_and_documentation_responses():
    paths = app.openapi()["paths"]
    list_schema = paths["/properties"]["get"]["responses"]["200"]["content"][
        "application/json"
    ]["schema"]
    assert list_schema == {
        "type": "array",
        "items": {"$ref": "#/components/schemas/PropertySummary"},
        "title": "Response List Properties Properties Get",
    }

    detail_schema = paths["/properties/{property_key}"]["get"]["responses"]["200"][
        "content"
    ]["application/json"]["schema"]
    assert detail_schema == {"$ref": "#/components/schemas/PropertyDocumentation"}
    assert "/properties/{property_key}/knowledge-panel" not in paths
