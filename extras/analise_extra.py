# -*- coding: utf-8 -*-
"""
Análises extras (não fazem parte dos resultados oficiais de experimentos.py).
Usam as MESMAS cargas e parâmetros, só contam coisas que os CSVs oficiais não mostram.

Uso (na raiz do repositório):  python3 extras/analise_extra.py
Saída: extras/resultados_extras.csv
"""
import csv
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))

from simes import parametros as P
from simes.cargas import ler_carga_arquivos, ler_carga_es
from simes.disco import DiscoHDD
from simes.es.cache import criar_cache
from simes.es.escalonadores import criar_escalonador
from simes.es.simulador import simular_es
from simes.arquivos.simulador import montar_sistema

CARGAS = os.path.join(os.path.dirname(AQUI), "cargas")


class DiscoQueConta(DiscoHDD):
    """DiscoHDD que conta quantos atendimentos não pagaram a latência rotacional
    (bloco seguinte ao último transferido) e quantos movimentos sem dados (ida à borda)."""

    def __init__(self):
        super().__init__()
        self.atendimentos = 0
        self.em_sequencia = 0
        self.idas_a_borda = 0

    def atender(self, bloco, n_blocos=1, tipo="L"):
        self.atendimentos += 1
        if self.ultimo_bloco is not None and bloco == self.ultimo_bloco + 1:
            self.em_sequencia += 1
        return super().atender(bloco, n_blocos, tipo)

    def mover(self, cilindro):
        self.idas_a_borda += 1
        return super().mover(cilindro)


def main():
    linhas = []

    # 1) X1: quantas requisições foram atendidas "em sequência" e quantas idas à borda
    for carga in ("sequencial", "aleatoria", "concentrada", "rajadas"):
        reqs = ler_carga_es(os.path.join(CARGAS, "es_%s.txt" % carga))
        for esc in ("FCFS", "SSTF", "SCAN"):
            disco = DiscoQueConta()
            simular_es(reqs, criar_escalonador(esc), disco, "interrupcao")
            linhas.append({"analise": "X1_sequencia", "configuracao": "%s/%s" % (carga, esc),
                           "indicador": "pct_atendimentos_sem_rotacao",
                           "valor": "%.1f" % (100.0 * disco.em_sequencia / disco.atendimentos)})
            linhas.append({"analise": "X1_sequencia", "configuracao": "%s/%s" % (carga, esc),
                           "indicador": "idas_a_borda", "valor": disco.idas_a_borda})

    # 2) X3: tempo do primeiro read depois do open × reads seguintes, no compilador
    sistema = montar_sistema("contigua")
    camada = sistema.camada
    tempos = {"primeiro_read": [], "reads_seguintes": []}
    ja_leu = set()
    for tempo, processo, op, args in ler_carga_arquivos(os.path.join(CARGAS, "fs_compilador.txt")):
        sistema.agora_ms = tempo
        antes = camada.tempo_ms
        args = [int(a) if a.isdigit() else a for a in args]
        getattr(sistema, op)(processo, *args)
        if op == "open":
            ja_leu.discard((processo, args[2]))
        if op == "read":
            chave = (processo, args[0])
            tipo = "reads_seguintes" if chave in ja_leu else "primeiro_read"
            tempos[tipo].append(camada.tempo_ms - antes)
            ja_leu.add(chave)
    for tipo, valores in tempos.items():
        linhas.append({"analise": "X3_compilador", "configuracao": tipo, "indicador": "n",
                       "valor": len(valores)})
        linhas.append({"analise": "X3_compilador", "configuracao": tipo, "indicador": "tempo_medio_ms",
                       "valor": "%.3f" % (sum(valores) / len(valores))})

    # 3) X6: tamanho das rajadas do sync periódico (write-back) e espera das leituras
    reqs = ler_carga_es(os.path.join(CARGAS, "es_reuso.txt"))
    for escrita in ("write-through", "write-back"):
        cache = criar_cache("LRU", 512, escrita)
        rajadas = []
        original = cache.sincronizar

        def sincronizar_contando():
            sujos = original()
            rajadas.append(len(sujos))
            return sujos
        cache.sincronizar = sincronizar_contando
        res = simular_es(reqs, criar_escalonador("FCFS"), DiscoHDD(), "interrupcao", cache=cache)
        leituras = [r.espera for r in res["concluidas"] if r.tipo == "L"]
        linhas.append({"analise": "X6_sync", "configuracao": "LRU-512/%s" % escrita,
                       "indicador": "blocos_por_sync", "valor": " ".join(str(x) for x in rajadas)})
        linhas.append({"analise": "X6_sync", "configuracao": "LRU-512/%s" % escrita,
                       "indicador": "espera_max_leituras_ms", "valor": "%.1f" % max(leituras)})

    # 4) X11: quanto do custo do write na encadeada vem da regra "i <= cursor recomeça do
    #    início". Compara a regra do enunciado (usada nos resultados oficiais) com uma
    #    variante em que reacessar o próprio bloco do cursor (i == cursor) não lê nada.
    from simes.arquivos import alocacao
    from simes.arquivos.simulador import simular_arquivos
    operacoes = ler_carga_arquivos(os.path.join(CARGAS, "fs_alocacao.txt"))
    regra_original = alocacao.AlocadorEncadeado.bloco_fisico

    def variante(self, fcb, i):
        if i == fcb.extra.get("cursor", -1):
            return fcb.blocos[i], []
        return regra_original(self, fcb, i)

    for nome, regra in (("regra_do_enunciado", regra_original), ("variante_i_igual_cursor", variante)):
        alocacao.AlocadorEncadeado.bloco_fisico = regra
        res = simular_arquivos(operacoes, montar_sistema("encadeada", total_blocos=20000))
        linhas.append({"analise": "X11_encadeada", "configuracao": nome, "indicador": "acessos_por_write",
                       "valor": "%.1f" % res["por_operacao"]["write"]["acessos_medios"]})
    alocacao.AlocadorEncadeado.bloco_fisico = regra_original

    with open(os.path.join(AQUI, "resultados_extras.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["analise", "configuracao", "indicador", "valor"])
        w.writeheader()
        w.writerows(linhas)
    for l in linhas:
        print("%-14s %-28s %-32s %s" % (l["analise"], l["configuracao"], l["indicador"], l["valor"]))


if __name__ == "__main__":
    main()
