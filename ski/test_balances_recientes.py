import unittest
from datetime import datetime, timedelta

from flask import Flask

from app import formato_monto, register_routes
from models import Balance, CuentaContable, Empresa, InformeEstadoResultados, Usuario, db
from test_importador import _balance


class PruebasBalancesRecientes(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            TESTING=True,
            SECRET_KEY="test",
            SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
        )
        db.init_app(self.app)
        self.app.jinja_env.filters["monto"] = formato_monto
        register_routes(self.app)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        empresa = Empresa(nombre="Empresa", rubro="Comercial")
        db.session.add(empresa)
        db.session.flush()
        usuario = Usuario(nombre="Usuario", correo="test@example.com", password_hash="x", empresa_id=empresa.id)
        db.session.add(usuario)
        db.session.commit()
        self.empresa_id = empresa.id
        self.client = self.app.test_client()
        with self.client.session_transaction() as sesion:
            sesion["usuario_id"] = usuario.id

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def subir(self, nombre, periodo=""):
        archivo = _balance([["Ventas", 0, 100, 0, 100, 0, 0, 0, 100]])
        return self.client.post(
            "/subir-balance",
            data={"balance_file": (archivo, nombre), "periodo": periodo},
            content_type="multipart/form-data",
        )

    def test_indicadores_se_actualizan_al_subir_y_eliminar(self):
        pagina = self.client.get("/dashboard").get_data(as_text=True)
        self.assertNotIn("$96,0 M", pagina)
        self.assertIn("Aún no hay datos para mostrar.", pagina)

        self.subir("balance_2024.xlsx")
        pagina = self.client.get("/dashboard").get_data(as_text=True)
        self.assertEqual(pagina.count("CLP 100"), 3)
        self.assertIn("2024", pagina)
        self.assertIn("Clasificación pendiente de revisión", pagina)

        primer_balance = Balance.query.first()
        self.subir("balance_2025.xlsx")
        ultimo_balance = Balance.query.order_by(Balance.id.desc()).first()
        ultimo_balance.cuentas[0].importe = 250
        db.session.commit()
        pagina = self.client.get("/dashboard").get_data(as_text=True)
        self.assertEqual(pagina.count("CLP 250"), 3)

        self.client.post(f"/mis-documentos/balances/{ultimo_balance.id}/eliminar")
        pagina = self.client.get("/dashboard").get_data(as_text=True)
        self.assertEqual(pagina.count("CLP 100"), 3)
        self.client.post(f"/mis-documentos/balances/{primer_balance.id}/eliminar")
        pagina = self.client.get("/dashboard").get_data(as_text=True)
        self.assertIn("Aún no hay datos para mostrar.", pagina)
        self.assertNotIn("CLP 100", pagina)
        self.subir("balance_2026.xlsx")
        self.client.post("/mis-documentos/eliminar-todo")
        pagina = self.client.get("/dashboard").get_data(as_text=True)
        self.assertIn("Aún no hay datos para mostrar.", pagina)
        self.assertNotIn("CLP 100", pagina)

    def test_indicadores_usan_las_categorias_y_muestran_cero_real(self):
        balance = Balance(empresa_id=self.empresa_id, archivo_nombre="balance.xlsx", periodo="2025")
        db.session.add(balance)
        db.session.flush()
        for codigo, categoria, importe in [
            ("001", "Operación", 100),
            ("002", "Inversión", 25),
            ("003", "Financiación", -125),
        ]:
            db.session.add(CuentaContable(
                balance_id=balance.id, codigo=codigo, nombre=categoria,
                categoria_niif=categoria, importe=importe, revisado=True,
            ))
        db.session.commit()
        pagina = self.client.get("/dashboard").get_data(as_text=True)
        self.assertIn("CLP 100", pagina)
        self.assertIn("CLP 125", pagina)
        self.assertIn("CLP 0", pagina)
        self.assertNotIn("Clasificación pendiente de revisión", pagina)

    def test_tres_recientes_y_cada_enlace_abre_su_balance(self):
        for anio in ("2022", "2023", "2024", "2025"):
            self.assertEqual(self.subir(f"balance_{anio}.xlsx", "2026").status_code, 302)

        balances = Balance.query.order_by(Balance.id).all()
        self.assertEqual([b.periodo for b in balances], ["2022", "2023", "2024", "2025"])
        pagina = self.client.get("/dashboard").get_data(as_text=True)
        self.assertNotIn("balance_2022.xlsx", pagina)
        for balance in balances[1:]:
            self.assertIn(balance.archivo_nombre, pagina)
            self.assertIn(f"/balances/{balance.id}/continuar", pagina)
        self.assertLess(pagina.index("balance_2025.xlsx"), pagina.index("balance_2024.xlsx"))

        response = self.client.get(f"/balances/{balances[1].id}/continuar", follow_redirects=True)
        self.assertIn("balance_2023.xlsx", response.get_data(as_text=True))
        self.assertIn("Ene – dic 2023", response.get_data(as_text=True))
        response = self.client.get(f"/balances/{balances[2].id}/continuar", follow_redirects=True)
        self.assertIn("balance_2024.xlsx", response.get_data(as_text=True))

    def test_periodo_manual_cuando_nombre_no_identifica_un_anio(self):
        self.subir("balance.xlsx", "2021")
        self.subir("balance_2023_2024.xlsx", "2024")
        self.subir("balance_2020_copia_2020.xlsx")
        balances = Balance.query.order_by(Balance.id).all()
        self.assertEqual([b.periodo for b in balances], ["2021", "2024", "2020"])
        respuesta = self.subir("sin_anio.xlsx")
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(Balance.query.count(), 3)
        pagina = self.client.get("/subir-balance").get_data(as_text=True)
        self.assertIn("Indica el año del balance con cuatro dígitos.", pagina)

    def test_balance_completado_abre_su_estado_de_resultados(self):
        self.subir("balance_2024.xlsx")
        anterior = Balance.query.first()
        db.session.add(InformeEstadoResultados(balance_id=anterior.id, archivo_nombre="informe.pdf", periodo="2024"))
        db.session.commit()
        self.subir("balance_2025.xlsx")
        respuesta = self.client.get(f"/balances/{anterior.id}/continuar", follow_redirects=True)
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("01 ene – 31 dic 2024", respuesta.get_data(as_text=True))

    def test_balances_de_otra_empresa_no_son_accesibles(self):
        otra = Empresa(nombre="Otra", rubro="Comercial")
        db.session.add(otra)
        db.session.flush()
        balance = Balance(empresa_id=otra.id, archivo_nombre="otro.xlsx", periodo="2025")
        db.session.add(balance)
        db.session.commit()
        self.client.get(f"/balances/{balance.id}/continuar")
        with self.client.session_transaction() as sesion:
            self.assertNotIn("balance_id", sesion)
        self.assertNotIn("otro.xlsx", self.client.get("/dashboard").get_data(as_text=True))

    def test_expiracion_de_borradores_se_mantiene(self):
        viejo = Balance(
            empresa_id=self.empresa_id, archivo_nombre="viejo.xlsx", periodo="2024",
            creado_en=datetime.utcnow() - timedelta(minutes=31),
        )
        completo = Balance(
            empresa_id=self.empresa_id, archivo_nombre="completo.xlsx", periodo="2023",
            creado_en=datetime.utcnow() - timedelta(minutes=31),
        )
        db.session.add_all([viejo, completo])
        db.session.flush()
        db.session.add(InformeEstadoResultados(balance_id=completo.id, archivo_nombre="informe.pdf", periodo="2023"))
        db.session.commit()
        pagina = self.client.get("/dashboard").get_data(as_text=True)
        self.assertNotIn("viejo.xlsx", pagina)
        self.assertIn("completo.xlsx", pagina)


if __name__ == "__main__":
    unittest.main()
