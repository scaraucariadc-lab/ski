import unittest

from sqlalchemy import text

from app import actualizar_esquema
from models import Balance, CompraPackInforme, Empresa, Pago, db
import test_balances_recientes


class PruebasHistorialPagos(unittest.TestCase):
    def setUp(self):
        self.fixture = test_balances_recientes.PruebasBalancesRecientes()
        self.fixture.setUp()
        self.client = self.fixture.client
        balance = Balance(empresa_id=self.fixture.empresa_id, archivo_nombre="balance.xlsx", periodo="2025")
        db.session.add(balance)
        db.session.flush()
        self.compra = CompraPackInforme(
            empresa_id=self.fixture.empresa_id, nombre_pack="Plus", informes_incluidos=3,
            informes_usados=1, precio=35970, medio_pago="Tarjeta de crédito",
        )
        self.pago = Pago(balance_id=balance.id, monto=12990, medio_pago="Transferencia bancaria")
        otra = Empresa(nombre="Otra empresa", rubro="Comercial")
        db.session.add(otra)
        db.session.flush()
        otro_balance = Balance(empresa_id=otra.id, archivo_nombre="otro.xlsx", periodo="2025")
        db.session.add(otro_balance)
        db.session.flush()
        self.otra_compra = CompraPackInforme(
            empresa_id=otra.id, nombre_pack="Pro", informes_incluidos=5,
            informes_usados=0, precio=49950,
        )
        self.otro_pago = Pago(balance_id=otro_balance.id, monto=10000, medio_pago="Transferencia bancaria")
        db.session.add_all([self.compra, self.pago, self.otra_compra, self.otro_pago])
        db.session.commit()

    def tearDown(self):
        self.fixture.tearDown()

    def test_quitar_pago_individual_conserva_creditos_y_registros(self):
        pagina = self.client.get("/mis-documentos").get_data(as_text=True)
        self.assertIn(f"/mis-documentos/pagos/pack/{self.compra.id}/ocultar", pagina)
        self.assertIn(f"/mis-documentos/pagos/informe/{self.pago.id}/ocultar", pagina)
        self.client.post(f"/mis-documentos/pagos/pack/{self.compra.id}/ocultar")
        pagina = self.client.get("/mis-documentos").get_data(as_text=True)
        self.assertNotIn(f"/mis-documentos/pagos/pack/{self.compra.id}/ocultar", pagina)
        self.assertIn(f"/mis-documentos/pagos/informe/{self.pago.id}/ocultar", pagina)
        self.assertTrue(db.session.get(CompraPackInforme, self.compra.id).oculto_historial)
        self.assertIn("2 restantes", self.client.get("/dashboard").get_data(as_text=True))
        self.client.post(f"/mis-documentos/pagos/informe/{self.pago.id}/ocultar")
        self.assertTrue(db.session.get(Pago, self.pago.id).oculto_historial)
        self.assertIn("No hay pagos en el historial.", self.client.get("/mis-documentos").get_data(as_text=True))

    def test_no_puede_ocultar_pagos_de_otra_empresa_y_vaciar_es_local(self):
        self.client.post(f"/mis-documentos/pagos/pack/{self.otra_compra.id}/ocultar")
        self.client.post(f"/mis-documentos/pagos/informe/{self.otro_pago.id}/ocultar")
        self.assertFalse(db.session.get(CompraPackInforme, self.otra_compra.id).oculto_historial)
        self.assertFalse(db.session.get(Pago, self.otro_pago.id).oculto_historial)
        self.client.post("/mis-documentos/pagos/ocultar-todos")
        self.assertTrue(db.session.get(CompraPackInforme, self.compra.id).oculto_historial)
        self.assertTrue(db.session.get(Pago, self.pago.id).oculto_historial)
        self.assertFalse(db.session.get(CompraPackInforme, self.otra_compra.id).oculto_historial)
        self.assertFalse(db.session.get(Pago, self.otro_pago.id).oculto_historial)
        self.assertIn("2 restantes", self.client.get("/dashboard").get_data(as_text=True))
        nueva = CompraPackInforme(
            empresa_id=self.fixture.empresa_id, nombre_pack="Express", informes_incluidos=1,
            informes_usados=0, precio=12990,
        )
        db.session.add(nueva)
        db.session.commit()
        self.assertIn(f"/mis-documentos/pagos/pack/{nueva.id}/ocultar", self.client.get("/mis-documentos").get_data(as_text=True))

    def test_migracion_conserva_pagos_existentes_y_es_repetible(self):
        with db.engine.begin() as connection:
            connection.execute(text("ALTER TABLE pagos DROP COLUMN oculto_historial"))
            connection.execute(text("ALTER TABLE compras_packs_informes DROP COLUMN oculto_historial"))
        actualizar_esquema()
        actualizar_esquema()
        db.session.expire_all()
        self.assertFalse(db.session.get(CompraPackInforme, self.compra.id).oculto_historial)
        self.assertFalse(db.session.get(Pago, self.pago.id).oculto_historial)


if __name__ == "__main__":
    unittest.main()
