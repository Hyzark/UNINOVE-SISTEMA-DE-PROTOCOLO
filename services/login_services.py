from repositories.login_repository import (
    atualizar_hash_senha,
    get_usuario_by_email,
    obter_hash_senha,
    registrar_primeiro_login,
)
from services.security.password import hash_password, verify_password


class CredenciaisInvalidasException(Exception):
    pass

class SenhaAtualInvalidaException(Exception):
    pass


def auth_password(email, password):
    result = get_usuario_by_email(email)

    if result is None:
        raise CredenciaisInvalidasException("Email ou senha inválidos.")

    senha_valida = verify_password(password, result[3])

    if not senha_valida:
        raise CredenciaisInvalidasException("Email ou senha inválidos.")

    primeiro_login = registrar_primeiro_login(result[0])
    return result[0], result[1], primeiro_login


def alterar_senha_usuario(user_id, senha_atual, nova_senha):
    hash_anterior = obter_hash_senha(user_id)
    if hash_anterior is None or not verify_password(senha_atual, hash_anterior):
        raise SenhaAtualInvalidaException("A senha atual está incorreta.")
    hash_novo = hash_password(nova_senha)
    if not atualizar_hash_senha(user_id, hash_anterior, hash_novo):
        raise SenhaAtualInvalidaException("A senha foi alterada em outra sessão. Entre novamente.")

