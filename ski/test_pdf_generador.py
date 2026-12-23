import unittest
from types import SimpleNamespace

from reportlab import rl_config

from pdf_generador import generar_pdf_estado


class PruebasEncabezadoPDF(unittest.TestCase):
    def test_encabezado_sin_descripcion_eliminada(self):
        empresa = SimpleNamespace(nombre="Empresa Prueba", moneda="CLP")
        balance = SimpleNamespace(periodo="2025")
        compresion = rl_config.pageCompression
        try:
            rl_config.pageCompression = 0
            for periodo_anterior in (None, "2024"):
                with self.subTest(periodo_anterior=periodo_anterior):
                    fila = {"tipo": "final", "concepto": "Resultado del periodo", "valor": 100}
                    if periodo_anterior:
                        fila["valor_anterior"] = 80
                    pdf = generar_pdf_estado(empresa, balance, [fila], periodo_anterior).getvalue()
                    self.assertTrue(pdf.startswith(b"%PDF"))
                    self.assertNotIn(b"Estado de Resultados por Funci", pdf)
                    self.assertIn(b"Empresa Prueba", pdf)
                    self.assertIn(b"31 de diciembre de 2025", pdf)
                    self.assertIn(b"Cifras expresadas en CLP", pdf)
                    if periodo_anterior:
                        self.assertIn(b"Comparado con el periodo 2024", pdf)
        finally:
            rl_config.pageCompression = compresion


if __name__ == "__main__":
    unittest.main()
