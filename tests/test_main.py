"""Integration tests

**Important:** you should run tests with PYTHONASYNCIODEBUG=1
"""

import asyncio
import pytest
import time
from unittest import mock
from unittest.mock import AsyncMock, Mock

import aiohttp
import psycopg2
from fastapi.testclient import TestClient

from folksonomy import db, models, settings
from folksonomy.api import app

test_client = TestClient(app)
access_token = None
date = int(time.time())


BARCODE_1 = "3701027900001"
BARCODE_2 = "3701027900002"
BARCODE_3 = "3701027900003"


SAMPLES = [
    {
        "product": BARCODE_1,
        "k": "color",
        "v": "red",
        "owner": "",
        "version": 1,
        "editor": "foo",
        "comment": "",
    },
    {
        "product": BARCODE_1,
        "k": "size",
        "v": "medium",
        "owner": "",
        "version": 1,
        "editor": "foo",
        "comment": "",
    },
    {
        "product": BARCODE_2,
        "k": "color",
        "v": "green",
        "owner": "",
        "version": 2,
        "editor": "foo",
        "comment": "",
    },
    {
        "product": BARCODE_2,
        "k": "size",
        "v": "small",
        "owner": "",
        "version": 1,
        "editor": "bar",
        "comment": "",
    },
    {
        "product": BARCODE_3,
        "k": "color",
        "v": "red",
        "owner": "",
        "version": 3,
        "editor": "foo",
        "comment": "",
    },
    {
        "product": BARCODE_1,
        "k": "private",
        "v": "private",
        "owner": "foo",
        "version": 1,
        "editor": "foo",
        "comment": "",
    },
    {
        "product": BARCODE_1,
        "k": "other",
        "v": "so-private",
        "owner": "bar",
        "version": 2,
        "editor": "bar",
        "comment": "",
    },
]

# useful to reference samples in tests
sample_by_keys = {(s["product"], s["k"], s["version"]): s for s in SAMPLES}


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def clean_db(event_loop):
    event_loop.run_until_complete(_clean_db())
    yield
    event_loop.run_until_complete(_close_pool())


async def _close_pool():
    # every test has its own event loop, so its own connection pool
    pool = db.conn.pop(asyncio.get_running_loop())
    pool.close()
    await pool.wait_closed()


async def _clean_db():
    async with db.transaction():
        await clean_data()


@pytest.fixture
def with_sample(event_loop):
    event_loop.run_until_complete(_with_sample())


async def _with_sample():
    async with db.transaction():
        await create_data(SAMPLES)


async def clean_data():
    # assert we are not in a production database
    cur, timing = await db.db_exec(
        """
        SELECT COUNT(*) as tags_count
        FROM folksonomy
        """
    )
    result = await cur.fetchone()
    if result and result[0] > 10:
        raise Exception("Database has %d items - refusing to run tests" % result[0])
    cur, timing = await db.db_exec(
        "TRUNCATE folksonomy; TRUNCATE folksonomy_versions; TRUNCATE auth;"
    )


async def create_data(samples):
    for sample in samples:
        data = dict(sample)
        target_version = sample["version"]
        data["version"] = 1  # mandatory for creation
        product_tag = models.ProductTag(**data)
        if target_version > 1:
            product_tag.v += " - 1"
        req, params = db.create_product_tag_req(product_tag)
        await db.db_exec(req, params)
        # make updates to upgrade versions
        for version in range(data["version"] + 1, target_version + 1):
            product_tag.v = sample["v"]
            if version < target_version:
                product_tag.v += " - %s" % version
            product_tag.version = version
            req, params = db.update_product_tag_req(product_tag)
            await db.db_exec(req, params)


@pytest.fixture
def auth_tokens(event_loop):
    event_loop.run_until_complete(_add_auth_tokens())


async def _add_auth_tokens():
    # add a token to auth foo and bar
    async with db.transaction():
        await db.db_exec(
            """
            INSERT INTO auth (user_id, token, last_use) VALUES
            ('foo','foo__Utest-token',current_timestamp AT TIME ZONE 'GMT'),
            ('bar','bar__Utest-token',current_timestamp AT TIME ZONE 'GMT')
            """
        )


class DummyResponse:
    def __init__(self, status, payload=None):
        self.status = status
        self.payload = payload or {}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args, **kwargs):
        pass

    async def json(self):
        return self.payload


class NonJsonResponse:
    """Mimics an auth server response carrying a non-JSON body (e.g. an
    HTML error page): ``json()`` raises as the real aiohttp response does.
    """

    def __init__(self, status):
        self.status = status

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args, **kwargs):
        pass

    async def json(self):
        raise aiohttp.ContentTypeError(
            Mock(), Mock(), status=self.status, message="HTML error page"
        )


def dummy_auth(self, auth_url, data=None, cookies=None):
    assert auth_url == "http://authserver/cgi/auth.pl", (
        "auth requests must go to the configured auth server"
    )
    success = False
    # reject or not based on password, which should always be "test" :-)
    if data is not None:
        if "password" in data and "user_id" in data:
            assert sorted(data.keys()) == ["body", "password", "user_id"]
            if data["password"] == "test":
                success = True
        elif cookies is not None:
            assert sorted(cookies.keys()) == ["session"]
            if "&test&" in cookies.get("session", ""):
                success = True
    # session token must be test !
    else:
        assert sorted(cookies.keys()) == ["session"]
        if "&test&" in cookies.get("session", ""):
            success = True
    if success:
        if cookies is not None:
            fields = cookies["session"].split("&")
            user_id = fields[fields.index("user_id") + 1]
        else:
            user_id = data["user_id"]
        return DummyResponse(200, {"user_id": user_id})
    else:
        return DummyResponse(403)


@pytest.fixture
def fake_authentication(monkeypatch):
    """Fake authentication using dummy_auth"""
    monkeypatch.setattr(settings, "AUTH_SERVER", "http://authserver")
    monkeypatch.setattr(aiohttp.ClientSession, "post", dummy_auth)


@pytest.fixture
def recorded_authentication(monkeypatch):
    """Fake authentication recording every URL the application tries to contact.

    The fake server behaves as an attacker-controlled server (asserting
    admin and moderator roles for any credentials) if the attacker URL is
    ever contacted, and as a rejecting server otherwise.
    """
    contacted = []

    def recording_auth(self, auth_url, data=None, cookies=None):
        contacted.append(auth_url)
        if auth_url.startswith("http://127.0.0.1:8899"):
            return DummyResponse(200, {"user": {"admin": 1, "moderator": 1}})
        return DummyResponse(403)

    monkeypatch.setattr(settings, "AUTH_SERVER", "http://authserver")
    monkeypatch.setattr(aiohttp.ClientSession, "post", recording_auth)
    return contacted


def remove_last_edit(data):
    for d in data:
        d.pop("last_edit")
    return data


async def check_tag(product, k, **kwargs):
    expected_data = dict(product=product, k=k, **kwargs)
    cols = list(expected_data.keys())
    async with db.transaction():
        cur, _ = await db.db_exec(
            f"""SELECT {",".join(cols)} FROM folksonomy WHERE product=%s AND k=%s""",
            (product, k),
        )
        assert cur.rowcount == 1, "Row exists in database"
        data = dict(zip(cols, await cur.fetchone()))
        assert data == expected_data


@pytest.mark.asyncio
async def test_versions_history(with_sample):
    # after sample insertions we have history
    async with db.transaction():
        cur, _ = await db.db_exec(
            """SELECT product, k, version, v, owner, editor, comment from folksonomy_versions"""
        )
        data = await cur.fetchall()
        data = [
            dict(zip(["product", "k", "version", "v", "owner", "editor", "comment"], d))
            for d in data
        ]
    assert len(data) == 11  # cumulated versions of SAMPLE
    # get data corresponding to sample (that is last version)
    data_by_keys = {(d["product"], d["k"], d["version"]): d for d in data}
    for k in sample_by_keys.keys():
        version_data = data_by_keys.pop(k)
        assert version_data == sample_by_keys[k]
    # 4 older versions remaining (other where popped)
    assert len(data_by_keys) == 4
    old_versions = [data_by_keys[k] for k in sorted(data_by_keys.keys())]
    assert old_versions == [
        {
            "product": "3701027900001",
            "k": "other",
            "version": 1,
            "v": "so-private - 1",
            "owner": "bar",
            "editor": "bar",
            "comment": "",
        },
        {
            "product": "3701027900002",
            "k": "color",
            "version": 1,
            "v": "green - 1",
            "owner": "",
            "editor": "foo",
            "comment": "",
        },
        {
            "product": "3701027900003",
            "k": "color",
            "version": 1,
            "v": "red - 1",
            "owner": "",
            "editor": "foo",
            "comment": "",
        },
        {
            "product": "3701027900003",
            "k": "color",
            "version": 2,
            "v": "red - 2",
            "owner": "",
            "editor": "foo",
            "comment": "",
        },
    ]


def test_hello(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {
        "message": "Hello folksonomy World! Tip: open /docs for documentation"
    }


def test_ping(client):
    response = client.get("/ping")
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_products_stats(with_sample, client):
    response = client.get("/products/stats")
    assert response.status_code == 200
    data = response.json()
    # Only public tags are shown
    assert sorted((d["product"], d["keys"], d["editors"]) for d in data) == [
        (BARCODE_1, 2, 1),  # bar user tag on product 1 is private, two tags are private
        (BARCODE_2, 2, 2),  # bar user tag on product 2 is public
        (BARCODE_3, 1, 1),
    ]


def get_product(client):
    response = client.get("/product/" + BARCODE_1)
    assert response.status_code == 200
    return response.json()


@pytest.mark.asyncio
async def test_products_list(with_sample, client):
    response = client.get("/products")
    assert response.status_code == 422
    data = response.json()
    assert "detail" in data
    assert data["detail"][0]["loc"] == ["query", "k"]
    assert data["detail"][0]["msg"] == "Field required"
    response = client.get("/products?v=red")
    assert response.status_code == 422
    data = response.json()
    assert "detail" in data
    assert data["detail"][0]["loc"] == ["query", "k"]
    assert data["detail"][0]["msg"] == "Field required"
    response = client.get("/products?k=color")
    assert response.status_code == 200
    data = response.json()
    assert sorted(data, key=lambda d: d["product"]) == [
        {"product": BARCODE_1, "k": "color", "v": "red"},
        {"product": BARCODE_2, "k": "color", "v": "green"},
        {"product": BARCODE_3, "k": "color", "v": "red"},
    ]
    response = client.get("/products?k=color&v=red")
    assert response.status_code == 200
    data = response.json()
    assert data == [
        {"product": BARCODE_1, "k": "color", "v": "red"},
        {"product": BARCODE_3, "k": "color", "v": "red"},
    ]
    # private one remains private
    response = client.get("/products?k=private")
    assert response.status_code == 200
    assert response.json() == []
    response = client.get("/products?k=private&v=private")
    assert response.status_code == 200
    assert response.json() == []
    # non existing
    response = client.get("/products?k=doesnotexists")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_products_list_empty_k(with_sample, client):
    # `k` is required: an empty or whitespace-only value must not match
    # every tag in the table
    for query in ("/products?k=", "/products?k=%20", "/products?k=%20%20"):
        response = client.get(query)
        assert response.status_code == 422
        data = response.json()
        assert "detail" in data
        assert data["detail"] == "k must be a non-empty string"
    # control: a real key still lists its tags
    response = client.get("/products?k=color")
    assert response.status_code == 200
    assert len(response.json()) == 3


@pytest.mark.asyncio
async def test_products_list_filter_code_no_match(with_sample, client):
    response = client.get("/products?k=color&code=3701027900000")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_products_list_filter_code(with_sample, client):
    response = client.get("/products?k=color&code=3701027900001,3701027900002")
    assert response.status_code == 200
    data = response.json()
    assert sorted(data, key=lambda d: d["product"]) == [
        {"product": BARCODE_1, "k": "color", "v": "red"},
        {"product": BARCODE_2, "k": "color", "v": "green"},
    ]


@pytest.mark.asyncio
async def test_products_list_filter_duplicate_code(with_sample, client):
    response = client.get("/products?k=color&code=3701027900001,3701027900001")
    assert response.status_code == 200
    data = response.json()
    assert sorted(data, key=lambda d: d["product"]) == [
        {"product": BARCODE_1, "k": "color", "v": "red"},
    ]


@pytest.mark.asyncio
async def test_products_list_private(with_sample, client, auth_tokens):
    response = client.get("/products?owner=foo&k=private")
    assert response.status_code == 401
    # with token
    headers = {"Authorization": "Bearer foo__Utest-token"}
    response = client.get("/products?owner=foo&k=private", headers=headers)
    assert response.status_code == 200
    assert response.json() == [
        {"product": "3701027900001", "k": "private", "v": "private"}
    ]
    response = client.get("/products?owner=foo&k=does-not-exists", headers=headers)
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_product(with_sample, client):
    response = client.get("/product/" + BARCODE_1)
    assert response.status_code == 200
    data = response.json()
    # only public data is visible
    assert len(data) == 2
    for d in data:
        d.pop("last_edit")
    assert sorted(data, key=lambda d: d["k"]) == [
        sample_by_keys[BARCODE_1, "color", 1],
        sample_by_keys[BARCODE_1, "size", 1],
    ]


@pytest.mark.asyncio
async def test_product_missing(with_sample, client):
    response = client.get("/product/0000000000000")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_product_key(with_sample, client):
    for k in ["color*", "color"]:
        response = client.get(f"/product/{BARCODE_1}/{k}*")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        remove_last_edit(data)
        assert data[0] == {
            "product": "3701027900001",
            "k": "color",
            "v": "red",
            "owner": "",
            "version": 1,
            "editor": "foo",
            "comment": "",
        }


@pytest.mark.asyncio
@pytest.mark.parametrize("hierarchy", [False, True], ids=["exact", "hierarchy"])
@pytest.mark.parametrize(
    "plain_key_exists", [False, True], ids=["only-hyphenated", "distinct-keys"]
)
async def test_product_key_preserves_hyphens(
    client, auth_tokens, hierarchy, plain_key_exists
):
    tags = {"material-type": "hyphenated", "material-type:source": "hyphen-child"}
    if plain_key_exists:
        tags.update({"materialtype": "plain", "materialtype:source": "plain-child"})
    for key, value in tags.items():
        response = client.post(
            "/product",
            headers={"Authorization": "Bearer foo__Utest-token"},
            json={"product": BARCODE_1, "k": key, "v": value},
        )
        assert response.status_code == 200

    key = "material-type*" if hierarchy else "material-type"
    response = client.get(f"/product/{BARCODE_1}/{key}")
    assert response.status_code == 200
    data = response.json()
    if hierarchy:
        assert [(tag["k"], tag["v"]) for tag in data] == [
            ("material-type", "hyphenated"),
            ("material-type:source", "hyphen-child"),
        ]
    else:
        assert (data["k"], data["v"]) == ("material-type", "hyphenated")


@pytest.mark.asyncio
async def test_key_stripped_on_get(with_sample, client):
    response = client.get(f"/product/{BARCODE_1}/ color  ")
    assert response.status_code == 200
    data = response.json()
    data.pop("last_edit")
    assert data == {
        "product": "3701027900001",
        "k": "color",
        "v": "red",
        "owner": "",
        "version": 1,
        "editor": "foo",
        "comment": "",
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("k", ["Color", "COLOR", "Color*"])
async def test_product_key_case_insensitive_on_get(with_sample, client, k):
    response = client.get(f"/product/{BARCODE_1}/{k}")
    assert response.status_code == 200
    data = response.json()
    if isinstance(data, list):
        assert [(tag["k"], tag["v"]) for tag in data] == [("color", "red")]
    else:
        assert (data["k"], data["v"]) == ("color", "red")


@pytest.mark.asyncio
async def test_product_key_invalid_chars_not_stripped_on_get(with_sample, client):
    # "col.or" is not a valid key: it must not silently resolve to "color"
    response = client.get(f"/product/{BARCODE_1}/col.or")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_product_key_missing(with_sample, client):
    response = client.get(f"/product/{BARCODE_1}/not-existing")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_product_key_versions(with_sample, client):
    # a product with 3 versions
    response = client.get(f"/product/{BARCODE_3}/color/versions")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 3
    data = sorted(data, key=lambda d: d["version"])
    remove_last_edit(data)
    assert data == [
        {
            "product": BARCODE_3,
            "k": "color",
            "v": "red - 1",
            "owner": "",
            "version": 1,
            "editor": "foo",
            "comment": "",
        },
        {
            "product": BARCODE_3,
            "k": "color",
            "v": "red - 2",
            "owner": "",
            "version": 2,
            "editor": "foo",
            "comment": "",
        },
        {
            "product": BARCODE_3,
            "k": "color",
            "v": "red",
            "owner": "",
            "version": 3,
            "editor": "foo",
            "comment": "",
        },
    ]


@pytest.mark.asyncio
async def test_product_key_versions_missing(with_sample, client):
    response = client.get(f"/product/{BARCODE_3}/not-existing/versions")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
@pytest.mark.parametrize("k", ["Color", "COLOR"])
async def test_product_key_versions_case_insensitive(with_sample, client, k):
    response = client.get(f"/product/{BARCODE_3}/{k}/versions")
    assert response.status_code == 200
    data = sorted(response.json(), key=lambda d: d["version"])
    assert [(entry["k"], entry["version"]) for entry in data] == [
        ("color", 1),
        ("color", 2),
        ("color", 3),
    ]


@pytest.mark.asyncio
async def test_products_stats_key(with_sample, client):
    response = client.get("/products/stats?k=color")
    assert response.status_code == 200
    data = sorted(response.json(), key=lambda d: d["product"])
    remove_last_edit(data)
    assert data == [
        {"product": BARCODE_1, "keys": 1, "editors": 1},
        {"product": BARCODE_2, "keys": 1, "editors": 1},
        {"product": BARCODE_3, "keys": 1, "editors": 1},
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("k", ["Color", "COLOR"])
async def test_products_stats_key_case_insensitive(with_sample, client, k):
    response = client.get(f"/products/stats?k={k}")
    assert response.status_code == 200
    data = sorted(response.json(), key=lambda d: d["product"])
    assert [entry["product"] for entry in data] == [BARCODE_1, BARCODE_2, BARCODE_3]


@pytest.mark.asyncio
async def test_products_stats_key_value(with_sample, client):
    response = client.get("/products/stats?k=color&v=red")
    assert response.status_code == 200
    data = sorted(response.json(), key=lambda d: d["product"])
    remove_last_edit(data)
    assert data == [
        {"product": BARCODE_1, "keys": 1, "editors": 1},
        {"product": BARCODE_3, "keys": 1, "editors": 1},
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "query",
    ["v=red", "k=&v=red", "k=%20%20&v=red", "v=%20red%20"],
)
async def test_products_stats_value_without_key(with_sample, client, query):
    # `v` only has meaning together with `k` ("k or k=v"); on its own it
    # must not be silently ignored, which would return stats for every
    # product instead of the filtered set the caller asked for.
    response = client.get(f"/products/stats?{query}")
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_products_list_key(with_sample, client):
    response = client.get("/products?k=color")
    assert response.status_code == 200
    data = sorted(response.json(), key=lambda d: d["product"])
    assert data == [
        {"product": BARCODE_1, "k": "color", "v": "red"},
        {"product": BARCODE_2, "k": "color", "v": "green"},
        {"product": BARCODE_3, "k": "color", "v": "red"},
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("k", ["Color", "COLOR"])
async def test_products_list_key_case_insensitive(with_sample, client, k):
    response = client.get(f"/products?k={k}")
    assert response.status_code == 200
    data = sorted(response.json(), key=lambda d: d["product"])
    assert data == [
        {"product": BARCODE_1, "k": "color", "v": "red"},
        {"product": BARCODE_2, "k": "color", "v": "green"},
        {"product": BARCODE_3, "k": "color", "v": "red"},
    ]


@pytest.mark.asyncio
async def test_products_list_key_value(with_sample, client):
    response = client.get("/products?k=color&v=red")
    assert response.status_code == 200
    data = sorted(response.json(), key=lambda d: d["product"])
    assert data == [
        {"product": BARCODE_1, "k": "color", "v": "red"},
        {"product": BARCODE_3, "k": "color", "v": "red"},
    ]


@pytest.mark.asyncio
async def test_keys_list(with_sample, client):
    response = client.get("/keys")
    assert response.status_code == 200
    data = sorted(response.json(), key=lambda d: d["k"])
    assert data == [
        {"k": "color", "count": 3, "values": 2},
        {"k": "size", "count": 2, "values": 2},
    ]

    response = client.get("/keys?q=col")
    assert response.status_code == 200
    assert response.json() == [{"k": "color", "count": 3, "values": 2}]

    response = client.get("/keys?q=siz")
    assert response.status_code == 200
    assert response.json() == [{"k": "size", "count": 2, "values": 2}]

    response = client.get("/keys?q=xyz")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_get_unique_values(with_sample, client):
    response = client.get("/values/color")
    assert response.status_code == 200
    assert response.json() == [
        {"v": "red", "product_count": 2},
        {"v": "green", "product_count": 1},
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("k", ["Color", "COLOR"])
async def test_get_unique_values_case_insensitive(with_sample, client, k):
    response = client.get(f"/values/{k}")
    assert response.status_code == 200
    assert response.json() == [
        {"v": "red", "product_count": 2},
        {"v": "green", "product_count": 1},
    ]


@pytest.mark.asyncio
async def test_get_unique_values_with_limit(with_sample, client):
    response = client.get("/values/color?limit=1")
    assert response.status_code == 200
    assert response.json() == [{"v": "red", "product_count": 2}]


@pytest.mark.asyncio
@pytest.mark.parametrize("limit", [-1, -100])
async def test_get_unique_values_rejects_negative_limit(with_sample, client, limit):
    response = client.get(f"/values/color?limit={limit}")
    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["loc"] == ["query", "limit"]
    assert error["type"] == "greater_than_equal"


@pytest.mark.asyncio
async def test_get_unique_values_with_zero_limit(with_sample, client):
    response = client.get("/values/color?limit=0")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_get_unique_values_accepts_limit_above_maximum(with_sample, client):
    response = client.get("/values/color?limit=1001")
    assert response.status_code == 200
    assert response.json() == [
        {"v": "red", "product_count": 2},
        {"v": "green", "product_count": 1},
    ]


@pytest.mark.asyncio
async def test_get_unique_values_with_filter(with_sample, client):
    response = client.get("/values/color?q=ed")
    assert response.status_code == 200
    assert response.json() == [{"v": "red", "product_count": 2}]


# samples with LIKE-special characters (% _ \) in keys and values,
# to check that the q search filters match them literally
SEARCH_SAMPLES = [
    {
        "product": BARCODE_1,
        "k": "recipe",
        "v": "100% juice",
        "owner": "",
        "version": 1,
        "editor": "foo",
        "comment": "",
    },
    {
        "product": BARCODE_2,
        "k": "recipe",
        "v": "1000 juice",
        "owner": "",
        "version": 1,
        "editor": "foo",
        "comment": "",
    },
    {
        "product": BARCODE_1,
        "k": "color",
        "v": "green",
        "owner": "",
        "version": 1,
        "editor": "foo",
        "comment": "",
    },
    {
        "product": BARCODE_2,
        "k": "color",
        "v": "red",
        "owner": "",
        "version": 1,
        "editor": "foo",
        "comment": "",
    },
    {
        "product": BARCODE_3,
        "k": "color",
        "v": "re_d",
        "owner": "",
        "version": 1,
        "editor": "foo",
        "comment": "",
    },
    {
        "product": BARCODE_1,
        "k": "note_path",
        "v": "a\\b",
        "owner": "",
        "version": 1,
        "editor": "foo",
        "comment": "",
    },
    {
        "product": BARCODE_2,
        "k": "note_path",
        "v": "ab",
        "owner": "",
        "version": 1,
        "editor": "foo",
        "comment": "",
    },
]


@pytest.fixture
def with_search_sample(event_loop):
    event_loop.run_until_complete(_with_search_sample())


async def _with_search_sample():
    async with db.transaction():
        await create_data(SEARCH_SAMPLES)


@pytest.mark.asyncio
async def test_keys_list_search_percent_is_literal(with_search_sample, client):
    # no key contains a literal '%': an unescaped pattern would return all keys
    response = client.get("/keys", params={"q": "%"})
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_keys_list_search_underscore_is_literal(with_search_sample, client):
    # only the note_path key contains a literal '_'
    response = client.get("/keys", params={"q": "_"})
    assert response.status_code == 200
    assert response.json() == [{"k": "note_path", "count": 2, "values": 2}]


@pytest.mark.asyncio
async def test_keys_list_search_substring_unchanged(with_search_sample, client):
    response = client.get("/keys", params={"q": "rec"})
    assert response.status_code == 200
    assert response.json() == [{"k": "recipe", "count": 2, "values": 2}]


@pytest.mark.asyncio
async def test_get_unique_values_search_percent_is_literal(with_search_sample, client):
    response = client.get("/values/recipe", params={"q": "100%"})
    assert response.status_code == 200
    assert response.json() == [{"v": "100% juice", "product_count": 1}]

    response = client.get("/values/recipe", params={"q": "%"})
    assert response.status_code == 200
    assert response.json() == [{"v": "100% juice", "product_count": 1}]


@pytest.mark.asyncio
async def test_get_unique_values_search_underscore_is_literal(
    with_search_sample, client
):
    # green and red both contain "re" + one character, only re_d contains "re_"
    response = client.get("/values/color", params={"q": "re_"})
    assert response.status_code == 200
    assert response.json() == [{"v": "re_d", "product_count": 1}]


@pytest.mark.asyncio
async def test_get_unique_values_search_backslash_is_literal(
    with_search_sample, client
):
    response = client.get("/values/note_path", params={"q": "a\\b"})
    assert response.status_code == 200
    assert response.json() == [{"v": "a\\b", "product_count": 1}]

    response = client.get("/values/note_path", params={"q": "\\"})
    assert response.status_code == 200
    assert response.json() == [{"v": "a\\b", "product_count": 1}]


@pytest.mark.asyncio
async def test_get_unique_values_search_substring_unchanged(with_search_sample, client):
    response = client.get("/values/recipe", params={"q": "100"})
    assert response.status_code == 200
    data = sorted(response.json(), key=lambda d: d["v"])
    assert data == [
        {"v": "100% juice", "product_count": 1},
        {"v": "1000 juice", "product_count": 1},
    ]


@pytest.mark.asyncio
async def test_get_unique_values_non_existing_key(with_sample, client):
    response = client.get("/values/non_existing_key")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_get_values_empty_params(with_sample, client):
    response = client.get("/values")
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_get_values_limit_codes_exceeded(with_sample, client):
    too_many_codes = ",".join(str(i) for i in range(1001))
    response = client.get(f"/values?codes={too_many_codes}")
    assert response.status_code == 422
    assert response.json()["detail"] == "Maximum 1000 products allowed"


@pytest.mark.asyncio
async def test_get_values_limit_codes_at_threshold(with_sample, client):
    exact_limit_codes = ",".join(str(i) for i in range(1000))
    response = client.get(f"/values?codes={exact_limit_codes}")
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_get_values_limit_keys_exceeded(with_sample, client):
    too_many_keys = ",".join(f"key_{i}" for i in range(1001))
    response = client.get(f"/values?keys={too_many_keys}")
    assert response.status_code == 422
    assert response.json()["detail"] == "Maximum 1000 keys allowed"


@pytest.mark.asyncio
async def test_get_values_limit_keys_at_threshold(with_sample, client):
    exact_limit_keys = ",".join(str(i) for i in range(1000))
    response = client.get(f"/values?keys={exact_limit_keys}")
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_get_values_only_keys(with_sample, client):
    response = client.get("/values?keys=color")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 3
    assert all(d["k"] == "color" for d in data)


@pytest.mark.asyncio
async def test_get_values_only_codes(with_sample, client):
    response = client.get(f"/values?codes={BARCODE_1}")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert all(d["product"] == BARCODE_1 for d in data)


@pytest.mark.asyncio
async def test_get_values_filter_codes_and_keys(with_sample, client):
    url = f"/values?codes={BARCODE_1}&keys=color"
    response = client.get(url)
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["product"] == BARCODE_1
    assert data[0]["k"] == "color"
    assert data[0]["v"] == "red"


@pytest.mark.asyncio
async def test_get_values_multi_filter(with_sample, client):
    url = f"/values?codes={BARCODE_1},{BARCODE_2}&keys=size"
    response = client.get(url)
    assert response.status_code == 200
    data = sorted(response.json(), key=lambda x: x["product"])
    assert len(data) == 2
    assert data[0]["product"] == BARCODE_1 and data[0]["v"] == "medium"
    assert data[1]["product"] == BARCODE_2 and data[1]["v"] == "small"


@pytest.mark.asyncio
async def test_get_values_wrong_owner(with_sample, client, auth_tokens):
    headers = {"Authorization": "Bearer foo__Utest-token"}
    response = client.get(f"/values?codes={BARCODE_1}&owner=bar", headers=headers)
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_get_values_authenticated(with_sample, client, auth_tokens):
    headers = {"Authorization": "Bearer bar__Utest-token"}
    response = client.get(f"/values?codes={BARCODE_1}&owner=bar", headers=headers)
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_get_values_unauthenticated(with_sample, client):
    response = client.get(f"/values?codes={BARCODE_1}&owner=bar")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_get_values_malformed_csv(with_sample, client):
    # Added spaces and extra commas
    url = f"/values?codes= {BARCODE_1} , {BARCODE_2} ,,&keys= color "
    response = client.get(url)
    assert response.status_code == 200
    data = response.json()
    assert len(data) >= 2


def test_auth_empty(client):
    response = client.post("/auth")
    assert response.status_code == 422


def test_auth_bad(monkeypatch, fake_authentication, client):
    # avoid waiting for 2 sec
    monkeypatch.setattr(settings, "FAILED_AUTH_WAIT_TIME", 0.1)
    response = client.post("/auth", data={"username": "foo", "password": "bar"})
    assert response.status_code == 401


def test_auth_ok(fake_authentication, client):
    response = client.post("/auth", data={"username": "off", "password": "test"})
    assert response.status_code == 200
    assert "token_type" in response.json()
    assert "access_token" in response.json()
    access_token = response.json()["access_token"]
    assert access_token.startswith("off__U")


async def _auth_entries(user_id):
    async with db.transaction():
        cur, _ = await db.db_exec(
            "SELECT user_id, admin, moderator FROM auth WHERE user_id = %s",
            (user_id,),
        )
        return await cur.fetchall()


def test_auth_host_header_cannot_redirect_auth_server(
    recorded_authentication, monkeypatch, client, event_loop
):
    """Regression test: the auth server must not be derived from the Host header.

    With a hostile Host header, an attacker-controlled server would assert
    admin / moderator roles for any credentials; the application must keep
    contacting the configured auth server instead.
    """
    # avoid waiting for too long on bad auth
    monkeypatch.setattr(settings, "FAILED_AUTH_WAIT_TIME", 0)
    response = client.post(
        "/auth",
        data={"username": "attacker", "password": "letmein"},
        headers={"Host": "127.0.0.1:8899"},
    )
    assert response.status_code == 401
    # only the configured auth server was contacted
    assert recorded_authentication == ["http://authserver/cgi/auth.pl"]
    # and no auth entry (hence no admin / moderator roles) was created
    assert event_loop.run_until_complete(_auth_entries("attacker")) == []


def test_auth_by_cookie_host_header_cannot_redirect_auth_server(
    recorded_authentication, monkeypatch, client, event_loop
):
    """Same regression test for the cookie based authentication"""
    # avoid waiting for too long on bad auth
    monkeypatch.setattr(settings, "FAILED_AUTH_WAIT_TIME", 0)
    response = client.post(
        "/auth_by_cookie",
        headers={
            "Host": "127.0.0.1:8899",
            "Cookie": "session=user_session&test&user_id&attacker",
        },
    )
    assert response.status_code == 401
    # only the configured auth server was contacted
    assert recorded_authentication == ["http://authserver/cgi/auth.pl"]
    # and no auth entry (hence no admin / moderator roles) was created
    assert event_loop.run_until_complete(_auth_entries("attacker")) == []


@pytest.mark.parametrize(
    "host",
    [
        "evil.example.com",
        "api.folksonomy.evil.example.com",
        "world.evil.example.com",
    ],
)
def test_auth_ignores_host_header(fake_authentication, client, host):
    """Normal login keeps working, whatever the Host header says.

    dummy_auth asserts that the request still goes to the configured
    auth server.
    """
    response = client.post(
        "/auth",
        data={"username": "off", "password": "test"},
        headers={"Host": host},
    )
    assert response.status_code == 200
    assert response.json()["access_token"].startswith("off__U")


@pytest.mark.asyncio
async def test_post_invalid(with_sample, client, auth_tokens):
    headers = {"Authorization": "Bearer foo__Utest-token"}
    # empty barcode
    response = client.post(
        "/product",
        headers=headers,
        json={"product": "", "version": 1, "k": "test", "v": "test"},
    )
    assert response.status_code == 422, (
        f'product = "" should return 422, got {response.status_code}'
    )
    # version 0, forbidden
    response = client.post(
        "/product",
        headers=headers,
        json={"product": "0000000000000", "version": 0, "k": "test", "v": "test"},
    )
    assert response.status_code == 422, (
        f"version != 1 should return 422, got {response.status_code}"
    )
    # version -1, forbidden
    response = client.post(
        "/product",
        headers=headers,
        json={"product": "0000000000000", "version": -1, "k": "test", "v": "test"},
    )
    assert response.status_code == 422, (
        f"version != 1 should return 422, got {response.status_code}"
    )
    # version not 1, forbidden
    response = client.post(
        "/product",
        headers=headers,
        json={"product": "0000000000000", "version": 9999, "k": "test", "v": "test"},
    )
    assert response.status_code == 422, (
        f"version != 1 should return 422, got {response.status_code}"
    )
    # non numeric barcode, forbidden
    response = client.post(
        "/product",
        headers=headers,
        json={"product": "aa", "version": 1, "k": "test", "v": "test"},
    )
    assert response.status_code == 422, (
        f"non numeric product should return 422, got {response.status_code}"
    )
    # empty key, forbidden
    response = client.post(
        "/product",
        headers=headers,
        json={"product": "0000000000000", "version": 1, "k": "", "v": "test"},
    )
    assert response.status_code == 422, (
        f'k="" should return 422, got {response.status_code}'
    )
    # empty value, forbidden
    response = client.post(
        "/product",
        headers=headers,
        json={"product": "0000000000000", "version": 1, "k": "ABCD", "v": "test"},
    )
    assert response.status_code == 422, (
        f"non lowercase k should return 422, got {response.status_code}"
    )
    # invalid k, forbidden
    response = client.post(
        "/product",
        headers=headers,
        json={"product": "0000000000000", "version": 1, "k": "$$", "v": "test"},
    )
    assert response.status_code == 422, (
        f"invalid k should return 422, got {response.status_code}"
    )
    # invalid owner
    response = client.post(
        "/product",
        headers=headers,
        json={
            "product": "0000000000000",
            "version": 1,
            "k": "aa",
            "v": "test",
            "owner": "someone_else",
        },
    )
    assert response.status_code == 422, (
        f"invalid owner should return 422, got {response.status_code}"
    )
    # invalid barcode with 25 digits
    response = client.post(
        "/product",
        headers=headers,
        json={
            "product": "1234567890123456789012345",
            "version": 1,
            "k": "aa",
            "v": "test",
        },
    )
    assert response.status_code == 422, (
        f"invalid barcode with 25 digits should return 422, got {response.status_code}"
    )
    # existing key value, forbidden
    response = client.post(
        "/product",
        headers=headers,
        json={"product": BARCODE_1, "version": 1, "k": "color", "v": "red"},
    )
    assert response.status_code == 422, (
        f"existing key value should return 422, got {response.status_code}"
    )


@pytest.mark.asyncio
async def test_post(with_sample, client, auth_tokens):
    headers = {"Authorization": "Bearer foo__Utest-token"}

    response = client.post(
        "/product",
        headers=headers,
        json={"product": BARCODE_1, "version": 1, "k": "test_new", "v": "test"},
    )
    assert response.status_code == 200, (
        f"valid new entry should return 200, got {response.status_code} {response.text}"
    )
    # created
    await check_tag(BARCODE_1, "test_new", v="test", version=1)

    response = client.post(
        "/product",
        headers=headers,
        json={"product": BARCODE_1, "version": 1, "k": "a-1:b_2:c-3:d_4", "v": "test"},
    )
    assert response.status_code == 200, (
        f"lowercase k with hyphen, underscore and number should return 200, got {response.status_code}"
    )
    # created
    await check_tag(BARCODE_1, "a-1:b_2:c-3:d_4", v="test", version=1)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "method,url,kwargs",
    [
        (
            "post",
            "/product",
            {"json": {"product": BARCODE_1, "version": 1, "k": "color", "v": "red"}},
        ),
        (
            "put",
            "/product",
            {"json": {"product": BARCODE_1, "version": 1, "k": "color", "v": "red"}},
        ),
        (
            "delete",
            f"/product/{BARCODE_1}/color",
            {"params": {"version": 1}},
        ),
    ],
)
async def test_product_tag_db_error_without_pgerror(
    auth_tokens, client, monkeypatch, method, url, kwargs
):
    """A DB error without pgerror returns a generic 503, not a 500.

    The raw connection error can carry host/port/user details, so it
    must not leak into the response.
    """
    raw_error = 'could not connect to server at "db.internal" (10.0.0.5), port 5432'

    async def _boom(*args, **kwargs):
        raise psycopg2.OperationalError(raw_error)

    monkeypatch.setattr(db, "db_exec", _boom)
    headers = {"Authorization": "Bearer foo__Utest-token"}

    response = getattr(client, method)(url, headers=headers, **kwargs)
    assert response.status_code == 503, (
        f"{method} with a pgerror-less DB error should return 503, got "
        f"{response.status_code} {response.text}"
    )
    assert "Database unavailable" in response.text
    assert raw_error not in response.text
    assert "db.internal" not in response.text


@pytest.mark.parametrize(
    "method,url,kwargs",
    [
        (
            "post",
            "/product",
            {"json": {"product": BARCODE_1, "version": 1, "k": "new", "v": "red"}},
        ),
        (
            "put",
            "/product",
            {"json": {"product": BARCODE_1, "version": 2, "k": "color", "v": "blue"}},
        ),
        ("delete", f"/product/{BARCODE_1}/color", {"params": {"version": 1}}),
        ("get", f"/product/{BARCODE_1}", {}),
    ],
)
def test_lost_connection(
    with_sample, auth_tokens, client, monkeypatch, method, url, kwargs
):
    """A connection lost during a request returns a 503, and the next one works"""
    db_exec = db.db_exec

    async def _lost_connection(query, params=()):
        if "folksonomy" in query:
            with pytest.raises(psycopg2.Error):
                await db_exec("SELECT pg_terminate_backend(pg_backend_pid())")
        return await db_exec(query, params)

    headers = {"Authorization": "Bearer foo__Utest-token"}
    with monkeypatch.context() as m:
        m.setattr(db, "db_exec", _lost_connection)
        response = getattr(client, method)(url, headers=headers, **kwargs)
    assert response.status_code == 503, response.text
    assert response.json() == {"detail": {"msg": "Database unavailable"}}

    response = getattr(client, method)(url, headers=headers, **kwargs)
    assert response.status_code == 200, response.text


def test_unreachable_database(client, monkeypatch):
    """A database that can't be reached returns a 503 without connection details"""
    monkeypatch.setattr(
        db,
        "get_conn",
        AsyncMock(side_effect=psycopg2.OperationalError("db.internal refused")),
    )
    origin = "https://world.openfoodfacts.org"
    response = client.get("/ping", headers={"Origin": origin})
    assert response.status_code == 503
    assert response.json() == {"detail": {"msg": "Database unavailable"}}
    # browsers can only read the error with the CORS headers
    assert response.headers["access-control-allow-origin"] == origin


@pytest.mark.asyncio
async def test_product_key_stripped_on_post(auth_tokens, client):
    headers = {"Authorization": "Bearer foo__Utest-token"}
    response = client.post(
        "/product",
        headers=headers,
        json={"product": BARCODE_1, "version": 1, "k": " test_new2  ", "v": "test"},
    )
    assert response.status_code == 200, (
        f"valid new entry should return 200, got {response.status_code} {response.text}"
    )
    # check created stripped
    await check_tag(BARCODE_1, "test_new2", v="test", version=1)
    # reachable:
    response = client.get(f"/product/{BARCODE_1}/test_new2")
    assert response.status_code == 200, (
        f"getting stripped key should return 200, got {response.status_code} {response.text}"
    )


@pytest.mark.asyncio
async def test_product_value_stripped_on_post(auth_tokens, client):
    headers = {"Authorization": "Bearer foo__Utest-token"}
    response = client.post(
        "/product",
        headers=headers,
        json={"product": BARCODE_1, "version": 1, "k": "test_new", "v": " a test   "},
    )
    assert response.status_code == 200, (
        f"valid new entry should return 200, got {response.status_code} {response.text}"
    )
    # check created stripped
    await check_tag(BARCODE_1, "test_new", v="a test", version=1)


@pytest.mark.asyncio
async def test_put_invalid(with_sample, client, auth_tokens):
    headers = {"Authorization": "Bearer foo__Utest-token"}
    response = client.put(
        "/product",
        headers=headers,
        json={"product": BARCODE_1, "k": "test_new", "v": "test", "version": 1},
    )
    assert response.status_code == 404, (
        f"new key should return 404, got {response.status_code} {response.text}"
    )

    response = client.put(
        "/product",
        headers=headers,
        json={"product": BARCODE_2, "k": "color", "v": "test", "version": 2},
    )
    assert response.status_code == 422, (
        f"invalid version should return 422, got {response.status_code} {response.text}"
    )


@pytest.mark.asyncio
async def test_put(with_sample, client, auth_tokens):
    headers = {"Authorization": "Bearer foo__Utest-token"}
    response = client.put(
        "/product",
        headers=headers,
        json={"product": BARCODE_1, "k": "color", "v": "purple", "version": 2},
    )
    assert response.status_code == 200, (
        f"valid new version should return 200, got {response.status_code} {response.text}"
    )
    await check_tag(BARCODE_1, "color", v="purple", version=2)
    # and again
    response = client.put(
        "/product",
        headers=headers,
        json={"product": BARCODE_1, "k": "color", "v": "brown", "version": 3},
    )
    assert response.status_code == 200, (
        f"valid new version should return 200, got {response.status_code} {response.text}"
    )
    await check_tag(BARCODE_1, "color", v="brown", version=3)


@pytest.mark.asyncio
async def test_delete_invalid(with_sample, client, auth_tokens):
    headers = {"Authorization": "Bearer foo__Utest-token"}
    response = client.delete(f"/product/{BARCODE_1}/not-existing")
    assert response.status_code == 422, (
        f"invalid auth should return 422, got {response.status_code} {response.text}"
    )

    response = client.delete(f"/product/{BARCODE_1}/color", headers=headers)
    assert response.status_code == 422, (
        f"missing version should return 422, got {response.status_code} {response.text}"
    )

    response = client.delete(
        f"/product/{BARCODE_2}/color?version=1",
        headers=headers,
    )
    assert response.status_code == 422, (
        f"invalid version should return 422, got {response.status_code} {response.text}"
    )

    response = client.delete(
        f"/product/{BARCODE_2}/color?version=3",
        headers=headers,
    )
    assert response.status_code == 422, (
        f"invalid version should return 422, got {response.status_code} {response.text}"
    )


@pytest.mark.asyncio
async def test_delete(with_sample, client, auth_tokens):
    headers = {"Authorization": "Bearer foo__Utest-token"}
    response = client.delete(
        f"/product/{BARCODE_1}/color?version=1",
        headers=headers,
    )
    assert response.status_code == 200, (
        f"valid version should return 200, got {response.status_code} {response.text}"
    )
    # assert False, "FIXME test it's not there !"
    # add anew
    response = client.post(
        "/product",
        headers=headers,
        json={"product": BARCODE_1, "version": 1, "k": "color", "v": "purple"},
    )
    assert response.status_code == 200, (
        f"valid new entry should return 200, got {response.status_code} {response.text}"
    )
    await check_tag(BARCODE_1, "color", v="purple", version=1)
    # and update
    response = client.put(
        "/product",
        headers=headers,
        json={"product": BARCODE_1, "version": 2, "k": "color", "v": "brown"},
    )
    assert response.status_code == 200, (
        f"update on new entry should return 200, got {response.status_code} {response.text}"
    )
    await check_tag(BARCODE_1, "color", v="brown", version=2)


@pytest.mark.asyncio
async def test_delete_case_insensitive(with_sample, client, auth_tokens):
    headers = {"Authorization": "Bearer foo__Utest-token"}
    response = client.delete(
        f"/product/{BARCODE_1}/Color?version=1",
        headers=headers,
    )
    assert response.status_code == 200, (
        f"uppercase key delete should return 200, got {response.status_code} {response.text}"
    )
    lookup = client.get(f"/product/{BARCODE_1}/color")
    assert lookup.status_code == 200
    assert lookup.json() == []


@pytest.mark.asyncio
async def test_auth_by_cookie(fake_authentication, monkeypatch, client):
    # avoid waiting for too long on bad auth
    monkeypatch.setattr(settings, "FAILED_AUTH_WAIT_TIME", 0.1)
    response = client.post("/auth_by_cookie")
    assert response.status_code == 422, (
        f"missing cookie should return 422, got {response.status_code} {response.text}"
    )

    response = client.post("/auth_by_cookie", headers={"Cookie": "session=test"})
    assert response.status_code == 422, (
        f"Malformed session cookie should return 422, got {response.status_code} {response.text}"
    )

    response = client.post(
        "/auth_by_cookie", headers={"Cookie": "session=user_session&test"}
    )
    assert response.status_code == 422, (
        f"Malformed session cookie should return 422, got {response.status_code} {response.text}"
    )

    response = client.post(
        "/auth_by_cookie",
        headers={
            "Cookie": "session=user_session&not-a-good-token&user_id&bibifricotin"
        },
        data={
            "username": "bibifricotin",
            "password": "wrong-password",
        },
    )
    assert response.status_code == 401, (
        f"Well formed cookie but invalid authentication credentials should return 401, got {response.status_code} {response.text}"
    )

    response = client.post(
        "/auth_by_cookie",
        headers={"Cookie": "session=user_session&test&user_id&bibifricotin"},
        data={"username": "bibifricotin", "password": "test"},
    )
    assert response.status_code == 200, (
        f"Well formed cookie and valid authentication credentials should return 200, got {response.status_code} {response.text}"
    )
    # token created
    async with db.transaction():
        cur, _ = await db.db_exec(
            """SELECT user_id FROM auth WHERE user_id = 'bibifricotin'"""
        )
        assert cur.rowcount == 1, (
            f"Well formed cookie and valid authentication credentials should create a token, got {cur.rowcount}"
        )


def _auth_server_returning(payload):
    def fake_post(self, auth_url, data=None, cookies=None):
        return DummyResponse(200, payload)

    return fake_post


def test_auth_by_cookie_stores_server_normalized_user_id(
    monkeypatch, client, event_loop
):
    """The token row must use the user_id the auth server returns.

    The cookie carries the user_id as the client supplied it, so a case
    variant would otherwise create a second token row for the same user
    instead of replacing the existing one.
    """
    monkeypatch.setattr(settings, "AUTH_SERVER", "http://authserver")
    monkeypatch.setattr(
        aiohttp.ClientSession,
        "post",
        _auth_server_returning(
            {"user_id": "caseuser", "user": {"admin": 0, "moderator": 0}}
        ),
    )
    response = client.post(
        "/auth_by_cookie",
        headers={"Cookie": "session=user_session&test&user_id&CASEUSER"},
    )
    assert response.status_code == 200
    assert response.json()["access_token"].startswith("caseuser__U")
    assert len(event_loop.run_until_complete(_auth_entries("caseuser"))) == 1
    assert event_loop.run_until_complete(_auth_entries("CASEUSER")) == []


def test_auth_stores_server_normalized_user_id(monkeypatch, client, event_loop):
    """Same normalization for the username/password login."""
    monkeypatch.setattr(settings, "AUTH_SERVER", "http://authserver")
    monkeypatch.setattr(
        aiohttp.ClientSession,
        "post",
        _auth_server_returning(
            {"user_id": "formuser", "user": {"admin": 0, "moderator": 0}}
        ),
    )
    response = client.post("/auth", data={"username": "FORMUSER", "password": "test"})
    assert response.status_code == 200
    assert response.json()["access_token"].startswith("formuser__U")
    assert len(event_loop.run_until_complete(_auth_entries("formuser"))) == 1
    assert event_loop.run_until_complete(_auth_entries("FORMUSER")) == []


@pytest.mark.parametrize(
    "auth_response",
    [
        NonJsonResponse(200),
        DummyResponse(200, {"user": {"admin": 0, "moderator": 0}}),
        DummyResponse(200, {"user_id": ""}),
        DummyResponse(200, ["unexpected"]),
    ],
)
@pytest.mark.parametrize(
    "url,kwargs",
    [
        ("/auth", {"data": {"username": "victim", "password": "wrong"}}),
        (
            "/auth_by_cookie",
            {"headers": {"Cookie": "session=user_session&wrong&user_id&victim"}},
        ),
    ],
)
def test_auth_requires_server_user_id(
    monkeypatch, client, event_loop, url, kwargs, auth_response
):
    """A 200 without a user_id doesn't prove who the user is: no token is created"""
    monkeypatch.setattr(settings, "AUTH_SERVER", "http://authserver")
    monkeypatch.setattr(
        aiohttp.ClientSession, "post", lambda *args, **kwargs: auth_response
    )
    response = client.post(url, **kwargs)
    assert response.status_code == 500, response.text
    assert event_loop.run_until_complete(_auth_entries("victim")) == []


@pytest.mark.asyncio
async def test_auth_by_cookie_non_json_auth_server_response(monkeypatch, client):
    """Issue #384: a non-JSON auth server response (e.g. an HTML error page)
    must not raise an unhandled parsing exception; the existing status
    handling must run instead.
    """
    # avoid waiting for too long on bad auth
    monkeypatch.setattr(settings, "FAILED_AUTH_WAIT_TIME", 0.1)
    # same as fake_authentication: point the configured auth server at
    # the fake host the test asserts requests go to
    monkeypatch.setattr(settings, "AUTH_SERVER", "http://authserver")

    def non_json_auth(status):
        def _fake(self, auth_url, data=None, cookies=None):
            assert auth_url == "http://authserver/cgi/auth.pl", (
                "auth requests must go to the configured auth server"
            )
            return NonJsonResponse(status)

        return _fake

    # 403 + HTML body -> 401 (with the brute-force delay), not a 500
    monkeypatch.setattr(aiohttp.ClientSession, "post", non_json_auth(403))
    with mock.patch(
        "folksonomy.routes.auth.asyncio.sleep", new_callable=AsyncMock
    ) as mock_sleep:
        response = client.post(
            "/auth_by_cookie",
            headers={"Cookie": "session=user_session&test&user_id&bibifricotin"},
        )
    # the 403 path must keep the brute-force delay
    mock_sleep.assert_any_await(settings.FAILED_AUTH_WAIT_TIME)
    assert response.status_code == 401, (
        f"non-JSON 403 response should return 401, got {response.status_code} {response.text}"
    )

    # 404 + HTML body -> the existing controlled 500 path, not an exception
    monkeypatch.setattr(aiohttp.ClientSession, "post", non_json_auth(404))
    response = client.post(
        "/auth_by_cookie",
        headers={"Cookie": "session=user_session&test&user_id&bibifricotin"},
    )
    assert response.status_code == 500, (
        f"non-JSON 404 response should return 500, got {response.status_code} {response.text}"
    )


@pytest.mark.asyncio
async def test_get_user_info_unauthenticated(client):
    """Test /user/me endpoint without authentication"""
    response = client.get("/user/me")
    assert response.status_code == 401
    assert "Authentication required" in response.json()["detail"]


@pytest.mark.asyncio
async def test_get_user_info_authenticated(client, auth_tokens):
    """Test /user/me endpoint with valid authentication"""
    headers = {"Authorization": "Bearer foo__Utest-token"}
    response = client.get("/user/me", headers=headers)
    assert response.status_code == 200
    data = response.json()

    # Check that all expected fields are present
    assert "user_id" in data
    assert "admin" in data
    assert "moderator" in data
    assert "user" in data

    # Check that user_id matches the authenticated user
    assert data["user_id"] == "foo"

    # Check that role fields are boolean values
    assert isinstance(data["admin"], bool)
    assert isinstance(data["moderator"], bool)
    assert isinstance(data["user"], bool)


@pytest.fixture
def moderator_headers(auth_tokens, event_loop):
    async def set_moderator():
        async with db.transaction():
            await db.db_exec(
                "UPDATE auth SET moderator = true WHERE user_id = %s", ("foo",)
            )

    event_loop.run_until_complete(set_moderator())
    return {"Authorization": "Bearer foo__Utest-token"}


async def property_rows():
    async with db.transaction():
        cur, _ = await db.db_exec(
            "SELECT product, k, v, version, owner, editor FROM folksonomy ORDER BY product, k, owner"
        )
        return await cur.fetchall()


@pytest.mark.asyncio
@pytest.mark.parametrize("field", ["old_property", "new_property"])
@pytest.mark.parametrize("invalid", ["", "   ", "INVALID KEY!", "bad::key", "bad/key"])
async def test_property_rename_rejects_invalid_names_without_changes(
    with_sample, client, moderator_headers, field, invalid
):
    before = await property_rows()
    payload = {"old_property": "color", "new_property": "colour"}
    payload[field] = invalid
    response = client.post(
        "/admin/property/rename", json=payload, headers=moderator_headers
    )
    assert response.status_code == 422, response.text
    assert await property_rows() == before


@pytest.mark.asyncio
@pytest.mark.parametrize("padded", [False, True])
async def test_property_rename_normalizes_names_and_preserves_valid_syntax(
    with_sample, client, moderator_headers, padded
):
    before = await property_rows()
    old, new = "color", "material-type:main_1"
    payload = {"old_property": old, "new_property": new}
    if padded:
        payload = {key: f" {value} " for key, value in payload.items()}
    response = client.post(
        "/admin/property/rename", json=payload, headers=moderator_headers
    )
    assert response.status_code == 200, response.text
    assert response.json()["renamed_products"] == 3
    assert response.json()["conflicting_products_resolved"] == 0
    expected = sorted(
        (product, new, value, version + 1, owner, "foo")
        if key == old and owner == ""
        else (product, key, value, version, owner, editor)
        for product, key, value, version, owner, editor in before
    )
    assert sorted(await property_rows()) == expected


@pytest.mark.asyncio
async def test_property_rename_rejects_same_normalized_name(
    with_sample, client, moderator_headers
):
    before = await property_rows()
    response = client.post(
        "/admin/property/rename",
        json={"old_property": " color ", "new_property": "color"},
        headers=moderator_headers,
    )
    assert response.status_code == 422, response.text
    assert await property_rows() == before


@pytest.mark.asyncio
async def test_property_rename_normalizes_names_before_resolving_conflicts(
    with_sample, client, moderator_headers
):
    old, new = "color", "material-type:main_1"
    async with db.transaction():
        await create_data(
            [
                {
                    "product": BARCODE_1,
                    "k": new,
                    "v": "blue",
                    "owner": "",
                    "version": 1,
                    "editor": "bar",
                    "comment": "",
                },
                {
                    "product": BARCODE_1,
                    "k": old,
                    "v": "private color",
                    "owner": "foo",
                    "version": 1,
                    "editor": "foo",
                    "comment": "",
                },
            ]
        )
    before = await property_rows()
    response = client.post(
        "/admin/property/rename",
        json={"old_property": f" {old} ", "new_property": f" {new} "},
        headers=moderator_headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["renamed_products"] == 2
    assert response.json()["conflicting_products_resolved"] == 1
    expected = sorted(
        (product, new, value, version + 1, owner, "foo")
        if key == old and owner == ""
        else (product, key, value, version, owner, editor)
        for product, key, value, version, owner, editor in before
        if not (product == BARCODE_1 and key == old and owner == "")
    )
    assert sorted(await property_rows()) == expected


@pytest.mark.asyncio
async def test_values_rejects_only_empty_segments(with_sample, client):
    for query in ["codes=,", "keys=,", "codes=,&keys=,", "codes=%20,%20"]:
        response = client.get(f"/values?{query}")
        assert response.status_code == 422, query


@pytest.mark.asyncio
async def test_values_ignores_empty_segments(with_sample, client):
    response = client.get(f"/values?codes={BARCODE_1},&keys=color,")
    assert response.status_code == 200
    assert [(row["product"], row["k"], row["v"]) for row in response.json()] == [
        (BARCODE_1, "color", "red")
    ]


@pytest.mark.asyncio
async def test_product_tags_empty_keys_returns_all_keys(with_sample, client):
    response = client.get(f"/product/{BARCODE_1}?keys=,")
    assert response.status_code == 200
    assert sorted(row["k"] for row in response.json()) == ["color", "size"]


@pytest.mark.parametrize(
    "url", [f"/product/{BARCODE_1}?", f"/values?codes={BARCODE_1}&"]
)
def test_keys_filter_ignores_case(with_sample, client, url):
    response = client.get(f"{url}keys=Color,SIZE")
    assert response.status_code == 200
    assert sorted(row["k"] for row in response.json()) == ["color", "size"]


@pytest.mark.asyncio
async def test_value_replace_normalizes_old_and_new_values(
    with_sample, client, moderator_headers
):
    before = await property_rows()
    response = client.post(
        "/admin/value/replace",
        json={"property": " color ", "old_value": " red ", "new_value": " blue "},
        headers=moderator_headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["renamed_products"] == 2
    expected = sorted(
        (product, key, "blue", version + 1, owner, "foo")
        if key == "color" and value == "red" and owner == ""
        else (product, key, value, version, owner, editor)
        for product, key, value, version, owner, editor in before
    )
    assert sorted(await property_rows()) == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid", ["", "   "])
async def test_value_replace_rejects_blank_old_value_without_changes(
    with_sample, client, moderator_headers, invalid
):
    before = await property_rows()
    response = client.post(
        "/admin/value/replace",
        json={"property": "color", "old_value": invalid, "new_value": "blue"},
        headers=moderator_headers,
    )
    assert response.status_code == 422, response.text
    assert await property_rows() == before


@pytest.mark.asyncio
@pytest.mark.parametrize("old_value", ["red", " red "])
async def test_value_replace_rejects_same_normalized_value_without_changes(
    with_sample, client, moderator_headers, old_value
):
    before = await property_rows()
    response = client.post(
        "/admin/value/replace",
        json={"property": "color", "old_value": old_value, "new_value": "red"},
        headers=moderator_headers,
    )
    assert response.status_code == 422, response.text
    assert await property_rows() == before
