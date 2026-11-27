# Hipóteses registradas ANTES de rodar os experimentos (25/11/2026, ~15h)

Escritas a partir do Silberschatz e das regras do modelo (parametros.py, disco.py, regras de
custo de sistema.py), sem ter executado `executar.py experimentos`.

X1 — Em todas as cargas, SSTF e SCAN têm deslocamento total e resposta média menores que o
FCFS. O ganho é maior onde a fila fica longa: na sequencial (o FCFS alterna entre as duas
regiões, a ~3.600 cilindros de distância, e satura: ~16 ms por requisição contra uma chegada a
cada ~6 ms) e nas rajadas (50 requisições juntas). Na sequencial, SSTF e SCAN ainda ganham
porque atendem em sequência blocos consecutivos do mesmo processo, sem latência rotacional.
O SSTF tem a menor resposta média; o SCAN tem a maior espera menor que a do SSTF (mais justo),
sobretudo na concentrada, onde o SSTF pode deixar as requisições fora da região quente esperando.

X2 — No disco rígido, a interrupção gasta muito menos CPU que o polling (polling = toda a
duração do atendimento, ~10 ms por requisição aleatória; interrupção = 8 × 0,017 = 0,136 ms).
No dispositivo rápido a relação se inverte: o atendimento de 8 blocos leva 8 × 0,008 = 0,064 ms,
menos que as 8 interrupções (0,136 ms), então o polling gasta menos CPU.

X3 — Os acessos por read/write são parecidos nas duas cargas (~1 bloco por operação de 4 KiB),
mas o tempo por operação é muito maior no banco de dados (acesso direto: cada read/write paga
busca + meia volta, ~5 ms) que no compilador (acesso sequencial: os reads seguintes de um mesmo
arquivo pegam o bloco seguinte e pagam só a transferência, 0,04 ms).

X4 — Os acessos por open crescem linearmente: profundidade d custa d + 1 leituras de diretório.
O tempo por open cresce bem menos que linearmente: os diretórios foram criados em sequência e,
com alocação contígua, ficam em blocos consecutivos, então só a primeira leitura do open paga a
latência rotacional; as demais pagam só a transferência.

X5 — A tabela global fica menor que a soma das tabelas por processo, porque há uma entrada
global por arquivo e uma entrada por processo por abertura: com 8 processos abrindo 3 páginas
cada (24 aberturas) entre 12 páginas, a soma das tabelas por processo chega a 24, a tabela
por processo a 3, a global a no máximo 12, e o contador de alguma página passa de 1 (vários
processos com a mesma página aberta).

X6 (M1) — A taxa de acerto cresce com a capacidade e satura quando a cache comporta todos os
blocos distintos tocados pela carga (estimativa: ~1.000 dos 4.000 blocos aparecem em 3.000
requisições Zipf); o teto fica perto de 60–70%, limitado pelas faltas compulsórias. LRU ≥ FIFO
nas capacidades pequenas; nas grandes as duas convergem (sem expulsões, a política não importa).
Write-back faz menos escritas físicas que write-through (regravações do mesmo bloco se juntam),
mas perde blocos na queda de energia (write-through perde 0); a perda cresce com a capacidade,
porque menos blocos sujos são expulsos (e gravados) antes da queda.

X11 (M6) — Contígua: menor custo por acesso (endereço direto), mas a fragmentação externa
provoca realocações nas extensões e pode provocar falhas de alocação mesmo com espaço livre.
Encadeada: sem falhas nem realocações, mas o acesso direto (seeks aleatórios nos arquivos
grandes) percorre a corrente e explode o número de acessos. FAT: mesma disposição da encadeada
sem os acessos extras — menos acessos por operação entre as quatro, mas tempo maior que a
contígua, porque os blocos ficam espalhados (descontinuidades > 0). Indexada: +1 leitura de
índice por bloco acessado e escritas de índice em create/extensão; acessos por operação
intermediários.
