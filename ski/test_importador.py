"""Pruebas del importador de Balancea.

Ejecutar desde la carpeta del proyecto (donde está importador.py):

    python -m unittest test_importador -v

Las pruebas crean pequeños Excel en memoria, así que no necesitan archivos.
Si además copias tus Excel reales a la carpeta 'pruebas_excel/' con estos
nombres, también se prueban con ellos:
    pruebas_excel/balance.xlsx
    pruebas_excel/libro_mayor.xlsx
"""
import io
import os
import unittest
from datetime import datetime

import openpyxl

from importador import (
    ImportadorInvalido,
    _a_float,
    buscar_movimientos,
    leer_cuentas_resultado,
    leer_movimientos_libro_mayor,
)

CARPETA_REAL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pruebas_excel")
ENCABEZADOS_MAYOR = ["Fecha", "Nº de transacción", "Detalle", "Debe", "Haber", "Saldo deudor", "Saldo acreedor"]


def _a_archivo(wb):
    """Guarda el libro en memoria y lo devuelve como si fuera un archivo subido."""
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer


def _balance(filas):
    """Arma un Excel con la estructura de Importador_balance.xlsx."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Balance"
    ws.append(["Cuentas", "Sumas", None, "Saldos", None, "Inventario", None, "Resultado", None])
    ws.append([None, "Débito", "Crédito", "Deudor", "Acreedor", "Activo", "Pasivo", "Pérdida", "Ganancia"])
    for fila in filas:
        ws.append(fila)
    wb.create_sheet("Instrucciones").append(["Instrucciones de uso"])
    return _a_archivo(wb)


def _libro_mayor(hojas, instrucciones="Instrucciones"):
    """hojas: lista de (nombre_hoja, nombre_cuenta, [filas]). Estructura de
    Importador_libro_mayor.xlsx: fila 1 nombre, fila 2 encabezados, datos desde la 3."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for nombre_hoja, nombre_cuenta, filas in hojas:
        ws = wb.create_sheet(nombre_hoja)
        ws.append(["Nombre de la cuenta:", nombre_cuenta])
        ws.append(ENCABEZADOS_MAYOR)
        for fila in filas:
            ws.append(fila)
    if instrucciones:
        ws = wb.create_sheet(instrucciones)
        ws.append(["Instrucciones de uso"])
        ws.append(["1. Escriba el nombre de la cuenta en la celda amarilla"])
        ws.append(["2. Complete los movimientos desde la fila 3"])
    return _a_archivo(wb)


class PruebasMontos(unittest.TestCase):
    def test_numeros_de_excel_no_cambian(self):
        self.assertEqual(_a_float(4258243738), 4258243738.0)
        self.assertEqual(_a_float(1234.5), 1234.5)
        self.assertEqual(_a_float(0), 0.0)

    def test_texto_formato_chileno(self):
        self.assertEqual(_a_float("150.000"), 150000.0)
        self.assertEqual(_a_float("1.234.567"), 1234567.0)
        self.assertEqual(_a_float("$ 150.000"), 150000.0)
        self.assertEqual(_a_float("1.234,50"), 1234.5)
        self.assertEqual(_a_float("12,5"), 12.5)
        self.assertEqual(_a_float("-2.500"), -2500.0)

    def test_vacios_y_texto(self):
        self.assertIsNone(_a_float(None))
        self.assertIsNone(_a_float(""))
        self.assertIsNone(_a_float("Pérdida"))


class PruebasBalance(unittest.TestCase):
    def test_lee_solo_cuentas_de_resultado(self):
        archivo = _balance([
            ["CAJA", 287950, 287950, 0, 0, 0, 0, 0, 0],
            ["VENTAS AFECTAS", 0, 4258243738, 0, 4258243738, 0, 0, 0, 4258243738],
            ["COSTO VENTAS AFECTAS", 2623316699, 0, 2623316699, 0, 0, 0, 2623316699, 0],
            ["Subtotal", 1, 1, 1, 1, 1, 1, 1, 1],
            ["Utilidad / Pérdida del ejercicio", None, None, None, None, 0, 0, 0, 5],
            ["Totales", 1, 1, 1, 1, 1, 1, 1, 1],
        ])
        cuentas = leer_cuentas_resultado(archivo)
        self.assertEqual(cuentas, [
            {"nombre": "VENTAS AFECTAS", "importe": 4258243738.0},
            {"nombre": "COSTO VENTAS AFECTAS", "importe": -2623316699.0},
        ])

    def test_columnas_borradas_da_mensaje_claro_y_no_indexerror(self):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Balance"
        ws.append(["Cuentas", "Sumas"])
        ws.append([None, "Débito", "Crédito"])
        ws.append(["Ventas", 0, 1000])
        with self.assertRaises(ImportadorInvalido) as error:
            leer_cuentas_resultado(_a_archivo(wb))
        self.assertIn("estructura", str(error.exception))

    def test_monto_ilegible_indica_fila(self):
        archivo = _balance([["Ventas", 0, 0, 0, 0, 0, 0, 0, "mil pesos"]])
        with self.assertRaises(ImportadorInvalido) as error:
            leer_cuentas_resultado(archivo)
        self.assertIn("fila 3", str(error.exception))

    def test_sin_hoja_balance(self):
        with self.assertRaises(ImportadorInvalido):
            leer_cuentas_resultado(_libro_mayor([("Caja", "Caja", [])]))


class PruebasLibroMayor(unittest.TestCase):
    def test_lee_movimientos_y_omite_instrucciones(self):
        archivo = _libro_mayor([
            ("4010110 VENTAS AFECTAS", "4010110 - VENTAS AFECTAS", [
                [datetime(2024, 1, 15), "V-0110-001", "Ventas a farmacias", 0, 212912187, 0, 212912187],
                [datetime(2024, 2, 28), "V-0110-002", "Licitación hospitales", 0, 851648747, 0, 1064560934],
            ]),
        ], instrucciones="Instrucciones de uso")
        resultado = leer_movimientos_libro_mayor(archivo)
        self.assertEqual(list(resultado), ["4010110 - VENTAS AFECTAS"])
        self.assertEqual(resultado["4010110 - VENTAS AFECTAS"][1], {
            "fecha": datetime(2024, 2, 28),
            "num_transaccion": "V-0110-002",
            "detalle": "Licitación hospitales",
            "debe": 0,
            "haber": 851648747.0,
            "saldo_deudor": 0,
            "saldo_acreedor": 1064560934.0,
        })

    def test_fecha_como_texto_y_montos_como_texto(self):
        archivo = _libro_mayor([("Caja", "Caja", [["15-01-2024", 1, "Arqueo", "115.180", "0", "115.180", ""]])])
        mov = leer_movimientos_libro_mayor(archivo)["Caja"][0]
        self.assertEqual(mov["fecha"], datetime(2024, 1, 15))
        self.assertEqual(mov["debe"], 115180.0)
        self.assertEqual(mov["saldo_acreedor"], 0)

    def test_fecha_invalida_indica_hoja_y_fila(self):
        archivo = _libro_mayor([("Caja", "Caja", [[datetime(2024, 1, 1), 1, "ok", 1, 0, 1, 0], ["31-02-2024", 2, "x", 1, 0, 2, 0]])])
        with self.assertRaises(ImportadorInvalido) as error:
            leer_movimientos_libro_mayor(archivo)
        self.assertIn("hoja 'Caja', fila 4", str(error.exception))

    def test_hoja_con_pocas_columnas_no_lanza_indexerror(self):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Caja"
        ws.append(["Nombre de la cuenta:", "Caja"])
        ws.append(["Fecha", "Nº de transacción", "Detalle", "Debe", "Haber"])
        ws.append([datetime(2024, 3, 1), "T-1", "Depósito", 500, 0])
        mov = leer_movimientos_libro_mayor(_a_archivo(wb))["Caja"][0]
        self.assertEqual((mov["debe"], mov["saldo_deudor"], mov["saldo_acreedor"]), (500.0, 0, 0))

    def test_cuenta_repetida_avisa_en_vez_de_sobrescribir(self):
        fila = [[datetime(2024, 1, 1), 1, "x", 100, 0, 100, 0]]
        archivo = _libro_mayor([("Ventas", "Ventas", fila), ("Ventas (2)", "Ventas", fila)])
        with self.assertRaises(ImportadorInvalido) as error:
            leer_movimientos_libro_mayor(archivo)
        self.assertIn("misma cuenta", str(error.exception))

    def test_archivo_sin_hojas_contables(self):
        wb = openpyxl.Workbook()
        wb.active.append(["Hola"])
        with self.assertRaises(ImportadorInvalido):
            leer_movimientos_libro_mayor(_a_archivo(wb))


class PruebasBusqueda(unittest.TestCase):
    def setUp(self):
        self.mayor = {
            "4010110 - VENTAS AFECTAS": ["ventas"],
            "1010640 IMPORTACIONES EN TRANSI": ["importaciones"],
            "Ventas": ["solo ventas"],
        }

    def test_codigo_y_mayusculas(self):
        self.assertEqual(buscar_movimientos(self.mayor, "Ventas afectas"), ["ventas"])

    def test_nombre_de_hoja_truncado(self):
        self.assertEqual(buscar_movimientos(self.mayor, "IMPORTACIONES EN TRANSITO"), ["importaciones"])

    def test_no_asigna_ventas_a_costo_de_ventas(self):
        self.assertEqual(buscar_movimientos(self.mayor, "Costo de ventas"), [])


@unittest.skipUnless(
    os.path.exists(os.path.join(CARPETA_REAL, "balance.xlsx"))
    and os.path.exists(os.path.join(CARPETA_REAL, "libro_mayor.xlsx")),
    "No hay archivos reales en pruebas_excel/",
)
class PruebasArchivosReales(unittest.TestCase):
    """Comprueba con tus Excel reales que cada cuenta de resultado encuentra su
    hoja y que la suma de Debe/Haber del libro mayor cuadra con el balance."""

    def test_cuadratura_balance_vs_libro_mayor(self):
        ruta_balance = os.path.join(CARPETA_REAL, "balance.xlsx")
        with open(ruta_balance, "rb") as f:
            cuentas = leer_cuentas_resultado(f)
        with open(os.path.join(CARPETA_REAL, "libro_mayor.xlsx"), "rb") as f:
            mayor = leer_movimientos_libro_mayor(f)

        ws = openpyxl.load_workbook(ruta_balance, data_only=True)["Balance"]
        sumas = {str(r[0]).strip(): (r[1] or 0, r[2] or 0) for r in ws.iter_rows(min_row=3, values_only=True) if r[0]}

        for cuenta in cuentas:
            with self.subTest(cuenta=cuenta["nombre"]):
                movimientos = buscar_movimientos(mayor, cuenta["nombre"])
                self.assertTrue(movimientos, "no se encontraron movimientos en el libro mayor")
                debito, credito = sumas[cuenta["nombre"]]
                self.assertAlmostEqual(sum(m["debe"] for m in movimientos), debito, places=2)
                self.assertAlmostEqual(sum(m["haber"] for m in movimientos), credito, places=2)


if __name__ == "__main__":
    unittest.main()
