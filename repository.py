"""Inicializa o banco aplicando as migrações pendentes."""

from migrations import run_migrations


def main():
    current, latest = run_migrations()
    print(f"Banco inicializado no esquema {current}/{latest}.")


if __name__ == "__main__":
    main()
