import sys
from streamlit.web.cli import main as streamlit_main


def main():
    sys.argv = ["streamlit", "run", "app.py"]
    streamlit_main()


if __name__ == "__main__":
    main()
