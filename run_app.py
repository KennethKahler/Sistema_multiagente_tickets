import os
import sys
from dotenv import load_dotenv
from streamlit.web import cli as stcli


def ruta_recurso(ruta_relativa: str) -> str:
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, ruta_relativa)
    return os.path.join(os.path.abspath("."), ruta_relativa)


if __name__ == "__main__":
    # Carga el archivo .env ubicado junto al .exe
    load_dotenv(os.path.join(os.getcwd(), ".env"))

    app_path = ruta_recurso("app.py")
    sys.argv = [
        "streamlit",
        "run",
        app_path,
        "--global.developmentMode=false",
    ]
    sys.exit(stcli.main())