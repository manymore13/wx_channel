import hashlib
import math
import os

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

_AES_BLOCK = 16


def aes_ecb_encrypt(plaintext: bytes, key: bytes) -> bytes:
    cipher = Cipher(algorithms.AES(key), modes.ECB())
    encryptor = cipher.encryptor()
    # PKCS7 padding
    pad_len = _AES_BLOCK - (len(plaintext) % _AES_BLOCK)
    padded = plaintext + bytes([pad_len]) * pad_len
    return encryptor.update(padded) + encryptor.finalize()


def aes_ecb_decrypt(ciphertext: bytes, key: bytes) -> bytes:
    cipher = Cipher(algorithms.AES(key), modes.ECB())
    decryptor = cipher.decryptor()
    padded = decryptor.update(ciphertext) + decryptor.finalize()
    pad_len = padded[-1]
    return padded[:-pad_len]


def aes_ecb_padded_size(plaintext_size: int) -> int:
    return math.ceil((plaintext_size + 1) / _AES_BLOCK) * _AES_BLOCK


def md5_hex(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def random_bytes(n: int) -> bytes:
    return os.urandom(n)
