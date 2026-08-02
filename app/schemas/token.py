from pydantic import BaseModel


# Réponse de POST /auth/login, au format défini par la norme OAuth2
# (c'est aussi le format qu'attend le bouton "Authorize" de Swagger).
class Token(BaseModel):
    # Le JWT lui-même : une longue chaîne "xxxxx.yyyyy.zzzzz" (en-tête.payload.signature).
    access_token: str
    # "bearer" = "porteur" : quiconque porte ce token est authentifié.
    # Le client devra l'envoyer dans l'en-tête HTTP :  Authorization: Bearer <access_token>
    # (noqa: S105 : ruff croit voir un mot de passe à cause du mot "token" ; c'est un simple type.)
    token_type: str = "bearer"  # noqa: S105
