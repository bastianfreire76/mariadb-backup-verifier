import subprocess as sp
from pathlib import Path


class LineaNoEncontradaError(Exception):
    pass

base_dir = Path.cwd()
backup_dir = base_dir / "backupdocker"
archivos = ["sakila-schema.sql","sakila-data.sql"]

def poblar_bd_produccion(nombre_cnt,user,passw):
    
    for arch in archivos:
        with open(arch,"rb") as carch:
            res = sp.run(["docker","exec","-i",f"{nombre_cnt}", "mariadb",f"-u{user}",f"-p{passw}"],input=carch.read(), 
                check=True)
            if res.returncode == 0:
                print(f"{arch} OK")
    print("BASE DE DATOS DE PRODUCCIÓN POBLADA")
   


def levantar_contenedor_produccion():
    #Levantar la base de "produccion"
    print("Levantando contenedor de producción...")
    return sp.run(["docker","compose","up","-d","--wait"],check=True)

def crear_backup(nombre_arch,nombre_cnt,user,passw):
   
    with open(nombre_arch,"w",encoding="utf-8") as rsql:
        print("Creando backup...")
        res = sp.run(["docker","exec",f"{nombre_cnt}", "mariadb-dump",f"-u{user}",f"-p{passw}", "sakila"], stdout=rsql, check=True, text=True)
        print("BACKUP CREADO (POR CHEQUEAR)")

    return nombre_arch

def chequear_backup_rapido(nombre_arch):
    linea_dump_creado = False
    with open(nombre_arch,"r",encoding = "latin-1") as rsql:         
        for linea in rsql.readlines():
            if "Dump completed" in linea:
                print(f"LINEA ENCONTRADA: {linea}")
                linea_dump_creado = True
                break

        if (linea_dump_creado):
                print("BACK UP OK")
                return(True)
        else:
            raise LineaNoEncontradaError("Linea no encontrada, debería aparecer: \"Dump completed\"")
            

def implementar_backup(nombre_cnt,user,passw,nombre_respaldo):

    sp.run(["docker","exec","-i",f"{nombre_cnt}","mariadb",f"-u{user}",f"-p{passw}","-e","CREATE DATABASE IF NOT EXISTS sakilaBackup;"],
                timeout=10, check=True, cwd=base_dir)
    with open(nombre_respaldo,"br") as rsql:
        res = sp.run(["docker","exec","-i",f"{nombre_cnt}","mariadb",f"-u{user}",f"-p{passw}","sakilaBackup"], input=rsql.read(), check=True, cwd=base_dir, capture_output=True)
        print(f"BACKUP IMPORTADO A CONTENEDOR: {nombre_cnt}")




def tablas_y_cantidad_de_filas(nombre_cnt,nombredb, user,passw):
    filas_por_tabla = {}
    
    res = sp.run(["docker","exec",f"{nombre_cnt}","mariadb",f"-u{user}",f"-p{passw}",f"{nombredb}","-e","SHOW TABLES;"],
                        capture_output= True, check=True, cwd=base_dir, text=True, timeout=20)
    tablas = res.stdout.strip("\n").split()[1:]

    for tabla in tablas:
        res = sp.run(["docker","exec",f"{nombre_cnt}","mariadb",f"-u{user}",f"-p{passw}",f"{nombredb}","-e",f"SELECT COUNT(*) FROM {tabla};"],
                        capture_output= True, check=True, cwd=base_dir, text=True)
        
        cantidad_por_tabla = res.stdout.replace("\n","").replace("COUNT(*)",f"{tabla} ").split(" ")
        filas_por_tabla[cantidad_por_tabla[0]] = int(cantidad_por_tabla[1])

    print(filas_por_tabla)
    return(filas_por_tabla)






        
def checkeo_backup():
    dict1 = tablas_y_cantidad_de_filas("mariadb-dev-prod","sakila","root","123")
    dict2 = tablas_y_cantidad_de_filas("mariadb-backup","sakilaBackup","root","123")

    if(dict1 == dict2):
        print("BACKUP EXITOSO")
        return(True)
    else:
        print("REVISAR BACKUP")
        return(False)

    





def detener_contenedor_respaldo():
    sp.run(["docker","compose","stop"],check=True,cwd=backup_dir)

def detener_contenedor_produccion():
    sp.run(["docker","compose","stop"],check=True)
    
def levantar_contenedor_respaldo():
    sp.run(["docker","compose","up","-d","--wait"],cwd=backup_dir, check=True)

def eliminar_contenedor_respaldo():
    sp.run(["docker","compose","down","-v"],cwd=backup_dir)


def flujo_principal():
    try:
        levantar_contenedor_produccion()
        levantar_contenedor_respaldo()
        print("### PASO 1 ###")
        #poblar_bd_produccion("mariadb-dev-prod","root","123")
        print("### PASO 2 ###")
       # nombre_bu = crear_backup("respaldo.sql","mariadb-dev-prod","root","123")
        print("### PASO 3 ###")
        chequear_backup_rapido("respaldo.sql")
        print("### PASO 4 ###")
        implementar_backup("mariadb-backup","root","123","respaldo.sql")
        print("### PASO 5 ###")
        checkeo_backup()

    except LineaNoEncontradaError as lne:
        print(lne)
         

    finally:
        detener_contenedor_produccion()
        eliminar_contenedor_respaldo()


if __name__ == "__main__":
    flujo_principal()
   
    





