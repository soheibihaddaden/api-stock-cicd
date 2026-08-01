# On importe ici tous les modèles, pour deux raisons :
# 1) pouvoir écrire simplement "from app.models import Product" ailleurs dans le projet ;
# 2) garantir que toutes les classes sont chargées, donc enregistrées dans Base.metadata,
#    avant l'appel à Base.metadata.create_all() (sinon certaines tables ne seraient pas créées).
from app.models.category import Category
from app.models.product import Product
from app.models.stock_movement import MovementType, StockMovement
from app.models.user import User

# __all__ : liste des noms "publics" exportés par le package.
# Cela documente l'intention et évite que les outils signalent des imports "inutilisés".
__all__ = ["Category", "MovementType", "Product", "StockMovement", "User"]
