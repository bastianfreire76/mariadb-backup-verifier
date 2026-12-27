import pytest, subprocess
from verificarbackup import (
    chequear_backup_rapido,
    LineaNoEncontradaError,
    levantar_contenedor_respaldo,
    implementar_backup,
    eliminar_contenedor_respaldo,
    comparar_dicts
)


#################################### FIXTURES #######################################################

#PREPARAR ARCHIVO DE PRUEBA, CON LÍNEA DE COMPROBACIÓN
@pytest.fixture
def archivo_ok(tmp_path):
    ruta_temp = tmp_path / "test_sql_ok.sql"
    with open(ruta_temp,"w", encoding="latin-1") as tso:
        tso.write("Dump completed")
    return ruta_temp

#PREPARAR ARCHIVO DE PRUEBA SIN LÍNEA DE COMPROBACIÓN
@pytest.fixture
def archivo_fail(tmp_path):
    ruta_temp = tmp_path / "test_sql_fail.sql"
    with open(ruta_temp,"w", encoding="latin-1") as tsf:
        tsf.write("Dummy line")
    return ruta_temp

#LEVANTAR EL CONTENEDOR DE RESPALDO Y BORRARLO AL TERMINAR
@pytest.fixture
def levantar_contenedor_resp():
    levantar_contenedor_respaldo()
    yield ["mariadb-backup","root","123"]
    eliminar_contenedor_respaldo()


#################################### PRUEBAS UNITARIAS ##############################################

def test_chequear_backup_rapido(archivo_ok):
    assert chequear_backup_rapido(archivo_ok)

def test_chequear_backup_rapido_dumpline_no_encontrada(archivo_fail):
    with pytest.raises(LineaNoEncontradaError):
        chequear_backup_rapido(archivo_fail)


@pytest.mark.parametrize("dict_prod,dict_backup,esperado",
                         [({'actor':2},{'actor':2},True),
                          ({'actor':2},{'actor':1},False),
                          ({'actor':2},{},False),
                          ({'actor':2,'actor2':4},{'actor':1,'actor2':5},False),
                          ]                
                         )

def test_chequear_dict(dict_prod,dict_backup,esperado):
    assert comparar_dicts(dict_prod,dict_backup) == esperado


#################################### PRUEBAS DE INTEGRACIÓN (USAN DOCKER) ###########################

def test_implementar_backup_sintaxis_invalida(levantar_contenedor_resp,archivo_fail):
    with pytest.raises(subprocess.CalledProcessError) as err:
        implementar_backup(*levantar_contenedor_resp,archivo_fail)
    assert  b"ERROR 1064" in err.value.stderr
