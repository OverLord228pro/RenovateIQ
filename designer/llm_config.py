import os
from dotenv import load_dotenv
from langchain_gigachat.chat_models import GigaChat


load_dotenv()

def get_model():
    model_name = os.getenv("GIGACHAT_MODEL", "GigaChat-2")
    credentials = os.getenv("GIGACHAT_CREDENTIALS")
    scope = os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS")
    model = GigaChat(credentials=credentials, scope=scope, model=model_name, temperature=0.3, ca_bundle_file="certs/russian_trusted_root_ca_pem.crt")

    return model

#MDFhMWMyMGMtMDAxZS03OGIwLWIxMmEtNWY2MjA0NmJmMmIzOjE1YTQyZTYzLTMxZTEtNDFhMS1iOTA3LWM5M2Y0NjVjNDZiOQ==