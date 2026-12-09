from app import models  # noqa: F401 (регистрирует таблицы)
from app.database import Base, engine


def main() -> None:
    Base.metadata.create_all(engine)
    print("Schema created")


if __name__ == "__main__":
    main()
