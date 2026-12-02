import hashlib

import bcrypt

def validar_politica_senha(password: str) -> str:
    regras_atendidas = (
        len(password) >= 12,
        any(letra.isalpha() and letra.isupper() for letra in password),
        any(caractere.isdigit() for caractere in password),
        any(not caractere.isalnum() and not caractere.isspace() for caractere in password),
    )
    if not all(regras_atendidas):
        raise ValueError(
            "A senha deve ter no mínimo 12 caracteres, uma letra maiúscula, "
            "um número e um caractere especial."
        )
    return password

def hash_password(password: str) -> str:
    validar_politica_senha(password)
    password_bytes = password.encode("utf-8")
    prefixo = ""
    if len(password_bytes) > 72:
        # bcrypt aceita até 72 bytes; pré-hash preserva suporte a senhas longas.
        password_bytes = hashlib.sha256(password_bytes).digest()
        prefixo = "sha256$"
    salt = bcrypt.gensalt()
    hashed_password = bcrypt.hashpw(password_bytes, salt)
    return prefixo + hashed_password.decode("utf-8")

def verify_password(password: str, hashed_password: str) -> bool:
    password_bytes = password.encode("utf-8")
    if hashed_password.startswith("sha256$"):
        password_bytes = hashlib.sha256(password_bytes).digest()
        hashed_password = hashed_password[len("sha256$"):]
    return bcrypt.checkpw(password_bytes, hashed_password.encode("utf-8"))
