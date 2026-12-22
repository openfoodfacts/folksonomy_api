from folksonomy.api import app


def test_product_tag_openapi_describes_exact_and_hierarchy_responses():
    endpoint = app.openapi()["paths"]["/product/{product}/{k}"]["get"]
    schema = endpoint["responses"]["200"]["content"]["application/json"]["schema"]
    tag = {"$ref": "#/components/schemas/ProductTag"}
    assert tag in schema["anyOf"]
    assert {"type": "array", "items": tag} in schema["anyOf"]
