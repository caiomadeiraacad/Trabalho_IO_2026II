# -*- coding: utf-8 -*-
"""
Módulo M1 — cache de blocos (buffer cache).

Referência: Silberschatz, 9ª ed., 13.4.3 (Caching) e 12.6 (Efficiency and Performance) — pesquisa.

Implementem CacheLRU e CacheFIFO com a interface abaixo. O simulador de E/S chama:

    ler(bloco) -> bool
        True se o bloco está na cache (acerto). Num acerto, a LRU atualiza a recência;
        a FIFO não muda nada.
    inserir(bloco) -> list[int]
        Chamado depois de uma falta de leitura, quando o bloco chega do disco. Se a cache
        estiver cheia, expulsa uma vítima (LRU: a usada há mais tempo; FIFO: a que entrou
        primeiro). Devolve os blocos SUJOS expulsos, que o simulador vai gravar no disco.
    escrever(bloco) -> list[int]
        Escrita do usuário. Coloca (ou atualiza) o bloco na cache e devolve a lista de blocos
        que precisam ser gravados no disco AGORA:
          write-through: o próprio bloco (+ sujos expulsos, que não existem nesta política);
          write-back:    só os blocos sujos expulsos; o bloco escrito fica marcado como sujo.
        Uma escrita conta como acesso para a LRU.
    sincronizar() -> list[int]
        Gravação periódica (a cada INTERVALO_SYNC_MS): devolve todos os blocos sujos e os
        marca como limpos.
    sujos() -> int
        Quantos blocos estão sujos agora (usado para medir a perda numa queda de energia).

Política de escrita: 'write-through' ou 'write-back'.
"""
from collections import OrderedDict


class Cache:
    nome = "?"

    def __init__(self, capacidade, escrita="write-back"):
        if escrita not in ("write-through", "write-back"):
            raise ValueError("escrita deve ser 'write-through' ou 'write-back'")
        self.capacidade = capacidade
        self.escrita = escrita

    def ler(self, bloco):
        raise NotImplementedError

    def inserir(self, bloco):
        raise NotImplementedError

    def escrever(self, bloco):
        raise NotImplementedError

    def sincronizar(self):
        raise NotImplementedError

    def sujos(self):
        raise NotImplementedError


class CacheLRU(Cache):
    nome = "LRU"

    def __init__(self, capacidade, escrita="write-back"):
        super().__init__(capacidade, escrita)
        # bloco -> True se está sujo. A ordem do OrderedDict é a ordem de expulsão:
        # o PRIMEIRO item é a próxima vítima.
        self.blocos = OrderedDict()

    def _usar(self, bloco):
        """LRU: o bloco acessado vai para o fim da ordem (vira o mais recente)."""
        self.blocos.move_to_end(bloco)

    def _colocar(self, bloco, sujo):
        """Coloca (ou atualiza) o bloco na cache. Devolve os blocos SUJOS expulsos."""
        if bloco in self.blocos:
            self.blocos[bloco] = self.blocos[bloco] or sujo
            self._usar(bloco)
            return []
        expulsos_sujos = []
        if len(self.blocos) >= self.capacidade:
            vitima, vitima_suja = self.blocos.popitem(last=False)
            if vitima_suja:
                expulsos_sujos.append(vitima)
        self.blocos[bloco] = sujo
        return expulsos_sujos

    def ler(self, bloco):
        if bloco in self.blocos:
            self._usar(bloco)
            return True
        return False

    def inserir(self, bloco):
        return self._colocar(bloco, sujo=False)

    def escrever(self, bloco):
        if self.escrita == "write-through":
            self._colocar(bloco, sujo=False)    # nada fica sujo, então nada sujo é expulso
            return [bloco]                      # o próprio bloco vai ao disco agora
        return self._colocar(bloco, sujo=True)  # write-back: só os sujos expulsos vão agora

    def sincronizar(self):
        lista_sujos = [b for b, sujo in self.blocos.items() if sujo]
        for b in lista_sujos:
            self.blocos[b] = False
        return lista_sujos

    def sujos(self):
        return sum(1 for sujo in self.blocos.values() if sujo)


class CacheFIFO(CacheLRU):
    """Igual à LRU, exceto que acessar um bloco não muda a ordem: sai quem entrou primeiro."""
    nome = "FIFO"

    def _usar(self, bloco):
        pass


CACHES = {"LRU": CacheLRU, "FIFO": CacheFIFO}


def criar_cache(nome, capacidade, escrita):
    try:
        return CACHES[nome](capacidade, escrita)
    except KeyError:
        raise ValueError("cache desconhecida: %s" % nome)
