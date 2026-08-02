# Module de configuration : toutes les valeurs réglables de l'application sont réunies ici.

# BaseSettings fonctionne comme un modèle Pydantic, mais va chercher ses valeurs dans les
# variables d'environnement (et le fichier .env). SettingsConfigDict sert à le configurer.
from pydantic_settings import BaseSettings, SettingsConfigDict


# Chaque attribut de cette classe devient un paramètre de configuration.
# Pour chaque attribut, pydantic-settings cherche une variable d'environnement du même nom.
class Settings(BaseSettings):
    # model_config : réglages de la classe elle-même (et non un paramètre de l'application).
    model_config = SettingsConfigDict(
        # Lire aussi le fichier .env s'il existe. Les vraies variables d'environnement
        # restent prioritaires sur le contenu du fichier.
        env_file=".env",
        # Encodage utilisé pour lire le fichier .env.
        env_file_encoding="utf-8",
        # Ignorer les variables du .env qui ne correspondent à aucun attribut (ex. POSTGRES_USER,
        # qui sert seulement à Docker). Sans ça, Pydantic lèverait une erreur "extra_forbidden".
        extra="ignore",
    )

    # Titre affiché en haut de la documentation Swagger (/docs).
    # Syntaxe "nom: type = valeur_par_défaut" : la valeur par défaut est utilisée si la variable est absente.
    PROJECT_NAME: str = "API de gestion de stock"

    # URL de connexion à PostgreSQL. La valeur par défaut correspond au développement local.
    DATABASE_URL: str = "postgresql+psycopg://stock:stock_password@localhost:5433/stock_db"

    # Clé secrète qui signe les JWT. Cette valeur par défaut ne sert qu'au développement :
    # en production, on la remplace OBLIGATOIREMENT via le fichier .env.
    # (noqa: S105 : ruff signale un secret écrit en dur ; c'est voulu pour le développement, et le
    # déploiement en staging/production fournit toujours une vraie clé, voir deploy/deploy.sh.)
    SECRET_KEY: str = "dev-secret-key-a-remplacer-en-production-0123456789abcdef"  # noqa: S105

    # Algorithme de signature des JWT. HS256 = HMAC + SHA-256, avec une seule clé secrète.
    ALGORITHM: str = "HS256"

    # Version de l'application, affichée par /health. Le pipeline CI/CD la fixe au moment du build
    # de l'image Docker (argument APP_VERSION = identifiant du commit) : on sait ainsi exactement
    # quel code tourne sur chaque serveur.
    APP_VERSION: str = "dev"

    # Durée de vie d'un token, en minutes. Pydantic convertit tout seul le texte "30" du .env en entier 30.
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # E-mail de l'administrateur créé au démarrage. "str | None" : texte OU None (= ne rien créer).
    FIRST_ADMIN_EMAIL: str | None = None

    # Mot de passe de cet administrateur.
    FIRST_ADMIN_PASSWORD: str | None = None


# On crée UNE SEULE instance au chargement du module. Tout le projet importe cet objet :
# from app.core.config import settings  puis  settings.DATABASE_URL
settings = Settings()
