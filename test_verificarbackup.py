import pytest
from verificarbackup import chequear_backup_rapido, LineaNoEncontradaError

@pytest.fixture
def archivo_ok(tmp_path):
    ruta_temp = tmp_path / "test_sql_ok.sql"
    with open(ruta_temp,"w", encoding="latin-1") as tso:
        tso.write("Dump completed")
    return ruta_temp

@pytest.fixture   
def archivo_fail(tmp_path):  
    ruta_temp = tmp_path / "test_sql_fail.sql"   
    with open(ruta_temp,"w", encoding = "latin-1") as tsf:
            tsf.write("Dummy line")

    return ruta_temp
    
        
def test_chequear_backup_rapido(archivo_ok):
    assert chequear_backup_rapido(archivo_ok)

def test_chequear_backup_rapido_fail(archivo_fail):
     with pytest.raises(LineaNoEncontradaError):
          chequear_backup_rapido(archivo_fail)

