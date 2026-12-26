"""Deal room routers (company side): administration, contract extras, deliverable files, payment extras."""
from . import contract_extras, creator_room, deal_admin, deliverable_extras, payment_extras

routers = (deal_admin.router, contract_extras.router, deliverable_extras.router, payment_extras.router,
           creator_room.router)

