import subprocess as sp
from pathlib import Path
import os
import re


base_dir = Path.cwd()
backup_dir = base_dir / "backupdocker"
archivos = ["sakila-schema.sql","sakila-data.sql"]

def poblar_bd_produccion(nombre_cnt,user,passw):
    try:
        sp.run(["docker","compose","up","-d","--wait"],check=True)
        for arch in archivos:
            with open(arch,"rb") as carch:
                res = sp.run(["docker","exec","-i",f"{nombre_cnt}", "mariadb",f"-u{user}",f"-p{passw}"],input=carch.read(), 
                    check=True)
                if res.returncode == 0:
                    print(f"{arch} OK")
        print("BASE DE DATOS DE PRODUCCIÓN POBLADA")
    finally:
        detener_contenedor_produccion()


def levantar_contenedor_produccion():
    #Levantar la base de "produccion"
    print("Levantando contenedor de producción...")
    return sp.run(["docker","compose","up","-d","--wait"],check=True)

def crear_backup(nombre_arch,nombre_cnt,user,passw):
    try:
        levantar_contenedor_produccion()
        with open(nombre_arch,"w",encoding="utf-8") as rsql:
            print("Creando backup...")
            res = sp.run(["docker","exec",f"{nombre_cnt}", "mariadb-dump",f"-u{user}",f"-p{passw}", "sakila"], stdout=rsql, check=True, text=True)
            print("BACKUP CREADO (POR CHEQUEAR)")
    finally:
        detener_contenedor_produccion()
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
        else:
            print("ERROR AL HACER EL BACKUP")

def implementar_backup(nombre_cnt,user,passw,nombre_respaldo):
    try:    
        levantar_contenedor_respaldo()
        sp.run(["docker","exec","-i",f"{nombre_cnt}","mariadb",f"-u{user}",f"-p{passw}","-e","CREATE DATABASE IF NOT EXISTS sakilaBackup;"],
                    timeout=10, check=True, cwd=base_dir)
        with open(nombre_respaldo,"br") as rsql:
            res = sp.run(["docker","exec","-i",f"{nombre_cnt}","mariadb",f"-u{user}",f"-p{passw}","sakilaBackup"],timeout=10, input=rsql.read(), check=True, cwd=base_dir, capture_output=True)
            if res.returncode == 1:
                detener_contenedor_respaldo()
            if res.returncode == 0:
                print(f"BACKUP IMPORTADO A CONTENEDOR: {nombre_cnt}")

    finally:
        detener_contenedor_respaldo()


        
def checkeo_backup(nombre_cnt_prod,nombre_cnt_backup,user,passw):
    filas_por_tabla_prod = {}
    filas_por_tabla_backup = {}



    levantar_contenedor_produccion()
    try:
        res = sp.run(["docker","exec",f"{nombre_cnt_prod}","mariadb",f"-u{user}",f"-p{passw}","sakila","-e","SHOW TABLES;"],
                         capture_output= True, check=True, cwd=base_dir, text=True, timeout=20)
        tablas = res.stdout.strip("\n").split()[1:]

        for tabla in tablas:
            res = sp.run(["docker","exec",f"{nombre_cnt_prod}","mariadb",f"-u{user}",f"-p{passw}","sakila","-e",f"SELECT COUNT(*) FROM {tabla};"],
                         capture_output= True, check=True, cwd=base_dir, text=True)
            
            cantidad_por_tabla = res.stdout.replace("\n","").replace("COUNT(*)",f"{tabla} ").split(" ")
            filas_por_tabla_prod[cantidad_por_tabla[0]] = int(cantidad_por_tabla[1])

        print("PRODUCCION")
        print(filas_por_tabla_prod)
    
    except sp.CalledProcessError as scp:
        print(f"ERROR: {scp}")
        detener_contenedor_produccion()

    finally:
        detener_contenedor_produccion()






    
    levantar_contenedor_respaldo()
    try:
        res = sp.run(["docker","exec",f"{nombre_cnt_backup}","mariadb",f"-u{user}",f"-p{passw}","sakilaBackup","-e","SHOW TABLES;"],
                            capture_output= True, check=True, cwd=base_dir, text=True, timeout=20)
        tablas = res.stdout.strip("\n").split()[1:]

        for tabla in tablas:
            res = sp.run(["docker","exec",f"{nombre_cnt_backup}","mariadb",f"-u{user}",f"-p{passw}","sakilaBackup","-e",f"SELECT COUNT(*) FROM {tabla};"],
                                     capture_output= True, check=True, cwd=base_dir, text=True)
            cantidad_por_tabla = res.stdout.replace("\n","").replace("COUNT(*)",f"{tabla} ").split(" ")
            filas_por_tabla_backup[cantidad_por_tabla[0]] = int(cantidad_por_tabla[1])

        print("BACKUP")    
        print(filas_por_tabla_backup)
        
        detener_contenedor_respaldo()
    except sp.CalledProcessError as scp:
        print(f"ERROR: {scp}")
        detener_contenedor_respaldo()

    finally:
        detener_contenedor_respaldo()

    if (sum(filas_por_tabla_backup.values()) == sum(filas_por_tabla_prod.values())):
        print("MISMA CANTIDAD DE TABLAS, OK")
    else:
        print("CANTIDAD DE TABLAS DISTINTAS, REVISAR")
    

    
    





def detener_contenedor_respaldo():
    sp.run(["docker","compose","stop"],check=True,cwd=backup_dir)

def detener_contenedor_produccion():
    sp.run(["docker","compose","stop"],check=True)
    
def eliminar_contenedor_produccion():
    sp.run(["docker","compose","down","-v"])

def levantar_contenedor_respaldo():
    sp.run(["docker","compose","up","-d","--wait"],cwd=backup_dir)

def eliminar_contenerdor_respaldo():
    os.chdir(backup_dir)
    sp.run(["docker","compose","down","-v"])

# poblar_bd_produccion() Descomentar cuando sea necesario.

def flujo_principal():
    print("### PASO 1 ###")
    poblar_bd_produccion("mariadb-dev-prod","root","123")
    print("### PASO 2 ###")
    nombre_bu = crear_backup("respaldo.sql","mariadb-dev-prod","root","123")
    print("### PASO 3 ###")
    chequear_backup_rapido(nombre_bu)
    print("### PASO 4 ###")
    implementar_backup("mariadb-backup","root","123",nombre_bu)
    print("### PASO 5 ###")
    checkeo_backup("mariadb-dev-prod","mariadb-backup","root","123")

flujo_principal()



#implementar_backup()
#checkeo_backup()





