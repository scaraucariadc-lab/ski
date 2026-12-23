import unittest

from flask import Flask
from werkzeug.security import check_password_hash

from app import register_routes
from models import Empresa, Usuario, db


class PruebasRegistro(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            TESTING=True,
            SECRET_KEY="test",
            SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
        )
        db.init_app(self.app)
        register_routes(self.app)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        empresa = Empresa(nombre="Empresa existente", rubro="Comercial")
        db.session.add(empresa)
        db.session.flush()
        usuario = Usuario(
            nombre="Usuario existente",
            correo="existente@example.com",
            password_hash="x",
            empresa_id=empresa.id,
        )
        db.session.add(usuario)
        db.session.commit()
        self.usuario_id = usuario.id
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def test_enlace_registro_sin_sesion_muestra_formulario(self):
        login = self.client.get("/login").get_data(as_text=True)
        self.assertIn('href="/registro"', login)
        respuesta = self.client.get("/registro")
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("Crea tu cuenta", respuesta.get_data(as_text=True))

    def test_registro_con_sesion_existente_y_cambio_de_cuenta(self):
        with self.client.session_transaction() as sesion:
            sesion["usuario_id"] = self.usuario_id
            sesion["balance_id"] = 123

        respuesta = self.client.get("/registro")
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("Crea tu cuenta", respuesta.get_data(as_text=True))
        with self.client.session_transaction() as sesion:
            self.assertEqual(sesion["usuario_id"], self.usuario_id)
            self.assertEqual(sesion["balance_id"], 123)

        respuesta = self.client.post("/registro", data={
            "nombre_empresa": "Nueva empresa",
            "rubro": "Comercial",
            "correo": "nueva@example.com",
            "password": "Password123",
        })
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(respuesta.headers["Location"], "/dashboard")
        usuario = Usuario.query.filter_by(correo="nueva@example.com").one()
        self.assertTrue(check_password_hash(usuario.password_hash, "Password123"))
        with self.client.session_transaction() as sesion:
            self.assertEqual(sesion["usuario_id"], usuario.id)
            self.assertNotIn("balance_id", sesion)

    def test_registro_fallido_conserva_sesion_existente(self):
        with self.client.session_transaction() as sesion:
            sesion["usuario_id"] = self.usuario_id
        respuesta = self.client.post("/registro", data={
            "nombre_empresa": "Otra empresa",
            "rubro": "Comercial",
            "correo": "existente@example.com",
            "password": "Password123",
        }, follow_redirects=True)
        self.assertIn("Ya existe una cuenta con ese correo.", respuesta.get_data(as_text=True))
        with self.client.session_transaction() as sesion:
            self.assertEqual(sesion["usuario_id"], self.usuario_id)


if __name__ == "__main__":
    unittest.main()
