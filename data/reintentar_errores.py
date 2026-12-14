import os
import time
import pandas as pd
from src.orchestrator import crear_cliente
from src.logger import LOG_PATH
from evaluar_lote import (
    INPUT_CSV,
    OUTPUT_CSV,
    contar_lineas_log,
    leer_registros_desde,
    procesar_con_reintento,
)


def reintentar_pendientes():
    if not os.path.exists(OUTPUT_CSV):
        raise FileNotFoundError(f"No se encontró {OUTPUT_CSV}.")

    df_orig = pd.read_csv(INPUT_CSV).set_index("ticket_id")
    df_res = pd.read_csv(OUTPUT_CSV)

    pendientes = df_res[df_res["estado_final"] == "ERROR"]
    if pendientes.empty:
        print("No hay tickets con ERROR pendientes por reprocesar.")
        return

    print(f"Reprocesando {len(pendientes)} tickets con ERROR...\n")
    client = crear_cliente()
    lineas_previas = contar_lineas_log(LOG_PATH)

    for idx, fila in pendientes.iterrows():
        ticket_id = str(fila["ticket_id"])
        texto_ticket = str(df_orig.loc[ticket_id, "texto_ticket"])
        debe_abstenerse = bool(fila["debe_abstenerse"])
        cat_esperada = str(fila["categoria_esperada"])
        prio_esperada = str(fila["prioridad_esperada"])
        tipo_caso = str(fila["tipo_caso"])

        print(f"Reintentando {ticket_id} ({tipo_caso})...", end=" ")
        inicio = time.perf_counter()

        try:
            salida = procesar_con_reintento(ticket_id, texto_ticket, client)
            latencia_ms = (time.perf_counter() - inicio) * 1000

            estado_final = salida["estado_final"]
            abstuvo_sistema = estado_final == "ABSTENCION"
            ejecutor = salida["ejecutor"] or {}
            verificador = salida["verificador"] or {}

            cat_predicha = ejecutor.get("categoria", "ABSTENCION")
            prio_predicha = ejecutor.get("prioridad", "N/A")

            df_res.loc[idx, "estado_final"] = estado_final
            df_res.loc[idx, "abstuvo_sistema"] = abstuvo_sistema
            df_res.loc[idx, "abstencion_correcta"] = abstuvo_sistema == debe_abstenerse
            df_res.loc[idx, "categoria_predicha"] = cat_predicha
            df_res.loc[idx, "prioridad_predicha"] = prio_predicha
            df_res.loc[idx, "equipo_resolutor"] = ejecutor.get("equipo_resolutor", "N/A")
            df_res.loc[idx, "aprobado_verificador"] = verificador.get("aprobado", None)
            df_res.loc[idx, "requiere_revision_humana"] = verificador.get("requiere_revision_humana", None)
            df_res.loc[idx, "latencia_e2e_ms"] = round(latencia_ms, 2)
            df_res.loc[idx, "error"] = None

            if not debe_abstenerse:
                df_res.loc[idx, "acierto_categoria"] = (not abstuvo_sistema) and (cat_predicha == cat_esperada)
                df_res.loc[idx, "acierto_prioridad"] = (not abstuvo_sistema) and (prio_predicha == prio_esperada)

            print(f"-> {estado_final} ({latencia_ms:.0f} ms)")

        except Exception as e:
            print(f"-> FALLÓ DE NUEVO: {e}")

        time.sleep(4.5)

    # Actualizar tokens desde los nuevos registros del JSONL
    registros_nuevos = leer_registros_desde(LOG_PATH, lineas_previas)
    if registros_nuevos:
        df_logs = pd.DataFrame(registros_nuevos)
        tokens_nuevos = df_logs.groupby("ticket_id").agg(
            llamadas_agentes=("agente", "count"),
            tokens_entrada=("tokens_entrada", "sum"),
            tokens_salida=("tokens_salida", "sum"),
            tokens_total=("tokens_total", "sum"),
        )
        for tid, vals in tokens_nuevos.iterrows():
            mask = df_res["ticket_id"] == tid
            for col in ["llamadas_agentes", "tokens_entrada", "tokens_salida", "tokens_total"]:
                df_res.loc[mask, col] = vals[col]

    df_res.to_csv(OUTPUT_CSV, index=False, encoding="utf-8-sig")

    validos = df_res[~df_res["debe_abstenerse"]]
    vagos = df_res[df_res["debe_abstenerse"]]

    print("\n" + "=" * 60)
    print("RESUMEN ACTUALIZADO (20 TICKETS)")
    print("=" * 60)
    print(f"Exactitud de gobernanza (global):  {df_res['abstencion_correcta'].mean() * 100:.1f}%")
    print(f"Detección de tickets vagos:        {vagos['abstuvo_sistema'].mean() * 100:.1f}% ({int(vagos['abstuvo_sistema'].sum())}/{len(vagos)})")
    print(f"Falsas abstenciones en válidos:    {validos['abstuvo_sistema'].mean() * 100:.1f}% ({int(validos['abstuvo_sistema'].sum())}/{len(validos)})")
    print("-" * 60)
    print(f"Exactitud de Categoría (válidos):  {validos['acierto_categoria'].mean() * 100:.1f}% ({int(validos['acierto_categoria'].sum())}/{len(validos)})")
    print(f"Exactitud de Prioridad (válidos):  {validos['acierto_prioridad'].mean() * 100:.1f}% ({int(validos['acierto_prioridad'].sum())}/{len(validos)})")
    print("-" * 60)
    print(f"Latencia promedio E2E:             {df_res['latencia_e2e_ms'].mean():.1f} ms")
    print(f"Tokens totales consumidos:         {int(df_res['tokens_total'].sum())}")
    print(f"Tokens promedio (ticket válido):   {validos['tokens_total'].mean():.1f}")
    print(f"Tokens promedio (ticket vago):     {vagos['tokens_total'].mean():.1f}")
    print("=" * 60)


if __name__ == "__main__":
    reintentar_pendientes()