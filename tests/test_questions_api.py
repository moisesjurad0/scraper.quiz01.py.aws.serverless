"""Behaviour of the Questions API, driven through HTTP against a fake table.

Each test describes what the code does today. Routes are listed in the
README table; the search tests follow the three /search/* endpoints.
"""
from conftest import make_item

BASE = "/api/v1/questions"


def keys(response):
    """(id, answer_text) pairs of the items in a scan or query response."""
    return sorted((i["id"], i["answer_text"]) for i in response.json()["Items"])


# --- health routes ---------------------------------------------------------

def test_ok_routes_return_ok(client):
    for path in ("/ok", "/test"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.json() == "ok"


# --- PUT / and GET /{id}/{answer_text} ------------------------------------

def test_put_then_get_returns_the_item(client):
    item = make_item()
    put = client.put(f"{BASE}/", json=item)
    assert put.status_code == 200
    assert put.json()["ResponseMetadata"]["HTTPStatusCode"] == 200

    got = client.get(f"{BASE}/q1/Paris")
    assert got.status_code == 200
    assert got.json()["Items"] == [item]
    assert got.json()["Count"] == 1


def test_put_same_key_overwrites_the_item(client):
    client.put(f"{BASE}/", json=make_item(is_correct=True))
    client.put(f"{BASE}/", json=make_item(is_correct=False))

    items = client.get(f"{BASE}/q1/Paris").json()["Items"]
    assert len(items) == 1
    assert items[0]["is_correct"] is False


def test_get_unknown_key_is_200_with_no_items(client):
    response = client.get(f"{BASE}/nope/nothing")
    assert response.status_code == 200
    assert response.json()["Items"] == []
    assert response.json()["Count"] == 0


def test_get_decodes_spaces_in_answer_text(client):
    item = make_item(answer_text="Paris is in France")
    client.put(f"{BASE}/", json=item)
    got = client.get(f"{BASE}/q1/Paris%20is%20in%20France")
    assert got.json()["Items"] == [item]


# --- GET / (scan) ----------------------------------------------------------

def test_get_all_on_an_empty_table(client):
    response = client.get(f"{BASE}/")
    assert response.status_code == 200
    assert response.json()["Items"] == []


def test_get_all_returns_every_item(client, seeded):
    response = client.get(f"{BASE}/")
    assert response.status_code == 200
    assert response.json()["Count"] == len(seeded)
    assert keys(response) == sorted((i["id"], i["answer_text"]) for i in seeded)


# --- PUT /batch ------------------------------------------------------------

def test_batch_put_writes_all_items(client):
    items = [make_item(answer_text=f"a{n}") for n in range(30)]  # > 25 per request
    response = client.put(f"{BASE}/batch", json=items)
    assert response.status_code == 200
    assert response.json() == {"message": "Items updated successfully"}
    assert client.get(f"{BASE}/").json()["Count"] == 30


def test_batch_put_empty_list_is_accepted(client):
    response = client.put(f"{BASE}/batch", json=[])
    assert response.status_code == 200
    assert client.get(f"{BASE}/").json()["Count"] == 0


# --- DELETE ----------------------------------------------------------------

def test_delete_removes_only_that_item(client, seeded):
    response = client.delete(f"{BASE}/q1/Paris")
    assert response.status_code == 200
    remaining = keys(client.get(f"{BASE}/"))
    assert ("q1", "Paris") not in remaining
    assert len(remaining) == len(seeded) - 1


def test_delete_unknown_key_is_still_200(client, seeded):
    response = client.delete(f"{BASE}/q9/none")
    assert response.status_code == 200
    assert client.get(f"{BASE}/").json()["Count"] == len(seeded)


# --- validation ------------------------------------------------------------

def test_put_missing_field_is_422(client):
    item = make_item()
    del item["answer_text"]
    response = client.put(f"{BASE}/", json=item)
    assert response.status_code == 422
    assert client.get(f"{BASE}/").json()["Count"] == 0


def test_put_wrong_type_is_422(client):
    response = client.put(f"{BASE}/", json=make_item(exam_number="not a number"))
    assert response.status_code == 422


def test_put_empty_body_is_422(client):
    assert client.put(f"{BASE}/", json={}).status_code == 422


def test_batch_with_one_invalid_item_writes_nothing(client):
    bad = make_item(answer_text="bad")
    del bad["id"]
    response = client.put(f"{BASE}/batch", json=[make_item(), bad])
    assert response.status_code == 422
    assert client.get(f"{BASE}/").json()["Count"] == 0


def test_batch_body_must_be_a_list(client):
    assert client.put(f"{BASE}/batch", json=make_item()).status_code == 422


def test_question_type_is_not_restricted_to_the_enum(client):
    """The model types question_type as str, so any text is stored."""
    response = client.put(f"{BASE}/", json=make_item(question_type="ANYTHING"))
    assert response.status_code == 200


def test_search_rejects_wrong_types(client):
    response = client.post(f"{BASE}/search/contains", json={"exam_number": "x"})
    assert response.status_code == 422


def test_query_eq_requires_id_and_answer_text(client):
    assert client.post(f"{BASE}/search/query_eq", json={"id": "q1"}).status_code == 422
    assert client.post(
        f"{BASE}/search/query_eq", json={"answer_text": "Paris"}
    ).status_code == 422


# --- search/begins_with ----------------------------------------------------

def test_begins_with_empty_body_returns_everything(client, seeded):
    response = client.post(f"{BASE}/search/begins_with", json={})
    assert response.status_code == 200
    assert response.json()["Count"] == len(seeded)


def test_begins_with_answer_text_prefix(client, seeded):
    response = client.post(
        f"{BASE}/search/begins_with", json={"answer_text": "Par"}
    )
    assert response.status_code == 200
    assert keys(response) == [
        ("q1", "Paris"), ("q1", "Parma"), ("q2", "Paris is in France"),
    ]


def test_begins_with_id_prefix(client, seeded):
    response = client.post(f"{BASE}/search/begins_with", json={"id": "q2"})
    assert response.status_code == 200
    assert keys(response) == [("q2", "Paris is in France"), ("q2", "Rome")]


def test_begins_with_combines_filters_with_and(client, seeded):
    response = client.post(
        f"{BASE}/search/begins_with",
        json={"answer_text": "Par", "is_correct": True},
    )
    assert keys(response) == [("q1", "Paris"), ("q2", "Paris is in France")]


def test_begins_with_no_match(client, seeded):
    response = client.post(
        f"{BASE}/search/begins_with", json={"answer_text": "zzz"}
    )
    assert response.status_code == 200
    assert response.json()["Items"] == []


def test_begins_with_matches_last_modified_by_prefix(client, seeded):
    response = client.post(
        f"{BASE}/search/begins_with", json={"last_modified": "2024-01"}
    )
    assert response.json()["Count"] == len(seeded)


# --- search/contains -------------------------------------------------------

def test_contains_empty_body_returns_everything(client, seeded):
    response = client.post(f"{BASE}/search/contains", json={})
    assert response.json()["Count"] == len(seeded)


def test_contains_exact_filters_on_type_number_and_flag(client, seeded):
    response = client.post(
        f"{BASE}/search/contains",
        json={"question_type": "CHECK", "exam_number": 2, "is_correct": False},
    )
    assert keys(response) == [("q2", "Rome")]


def test_contains_false_flag_is_a_real_filter(client, seeded):
    response = client.post(f"{BASE}/search/contains", json={"is_correct": False})
    assert keys(response) == [("q1", "Lyon"), ("q1", "Parma"), ("q2", "Rome")]


def test_contains_last_modified_substring(client, seeded):
    hit = client.post(f"{BASE}/search/contains", json={"last_modified": "01-01T"})
    assert hit.json()["Count"] == len(seeded)
    miss = client.post(f"{BASE}/search/contains", json={"last_modified": "1999"})
    assert miss.json()["Items"] == []


# --- search/query_eq -------------------------------------------------------

def test_query_eq_by_full_key(client, seeded):
    response = client.post(
        f"{BASE}/search/query_eq", json={"id": "q1", "answer_text": "Paris"}
    )
    assert response.status_code == 200
    assert keys(response) == [("q1", "Paris")]


def test_query_eq_filters_on_other_attributes(client, seeded):
    hit = client.post(
        f"{BASE}/search/query_eq",
        json={"id": "q1", "answer_text": "Parma", "is_correct": False},
    )
    assert keys(hit) == [("q1", "Parma")]

    miss = client.post(
        f"{BASE}/search/query_eq",
        json={"id": "q1", "answer_text": "Parma", "is_correct": True},
    )
    assert miss.status_code == 200
    assert miss.json()["Items"] == []
