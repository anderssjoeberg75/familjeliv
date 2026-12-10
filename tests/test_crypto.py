import pytest
from cryptography.exceptions import InvalidTag

from app import crypto


def test_encrypt_and_decrypt_text():
    key = crypto.new_key()
    token = crypto.enc(key, "Mormors kalops")
    assert "kalops" not in token
    assert token.startswith("v1:")
    assert crypto.dec(key, token) == "Mormors kalops"


def test_same_text_encrypts_differently_each_time():
    key = crypto.new_key()
    assert crypto.enc(key, "mjölk") != crypto.enc(key, "mjölk")


def test_none_stays_none():
    key = crypto.new_key()
    assert crypto.enc(key, None) is None
    assert crypto.dec(key, None) is None


def test_wrong_key_cannot_decrypt():
    token = crypto.enc(crypto.new_key(), "hemligt")
    with pytest.raises(InvalidTag):
        crypto.dec(crypto.new_key(), token)


def test_tampered_ciphertext_is_detected():
    key = crypto.new_key()
    token = crypto.enc(key, "hemligt")
    raw = bytearray(crypto._b64d(token[3:]))
    raw[-1] ^= 1
    with pytest.raises(InvalidTag):
        crypto.dec(key, "v1:" + crypto._b64e(bytes(raw)))


def test_plain_text_is_refused_instead_of_passed_through():
    with pytest.raises(ValueError):
        crypto.dec(crypto.new_key(), "inte krypterat")


def test_json_round_trip():
    key = crypto.new_key()
    assert crypto.dec_json(key, crypto.enc_json(key, ["500 g färs", "lök"])) == ["500 g färs", "lök"]


def test_wrap_key_with_password():
    dek = crypto.new_key()
    salt = crypto.new_salt()
    wrapped = crypto.wrap(crypto.kek_from_secret("hemligt123", salt), dek)
    assert dek not in wrapped
    assert crypto.unwrap(crypto.kek_from_secret("hemligt123", salt), wrapped) == dek
    with pytest.raises(InvalidTag):
        crypto.unwrap(crypto.kek_from_secret("fel-lösen", salt), wrapped)


def test_key_from_session_token_is_stable_and_token_specific():
    assert crypto.key_from_token("abc") == crypto.key_from_token("abc")
    assert crypto.key_from_token("abc") != crypto.key_from_token("abd")
