from app.core.security import hash_password, verify_password


def test_hash_is_argon2id_and_not_plaintext():
    password = "correct-horse-battery-staple"

    hashed = hash_password(password)

    assert hashed != password
    assert password not in hashed
    assert hashed.startswith("$argon2id$")


def test_hash_is_salted():
    password = "correct-horse-battery-staple"

    assert hash_password(password) != hash_password(password)


def test_verify_correct_password():
    password = "correct-horse-battery-staple"

    assert verify_password(password, hash_password(password)) is True


def test_verify_incorrect_password():
    hashed = hash_password("correct-horse-battery-staple")

    assert verify_password("wrong-password", hashed) is False


def test_verify_missing_or_malformed_hash():
    assert verify_password("anything", None) is False
    assert verify_password("anything", "") is False
    assert verify_password("anything", "not-an-argon2-hash") is False
