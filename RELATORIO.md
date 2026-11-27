# Relatório — SimES: simulador de E/S e de sistema de arquivos

**Integrantes:** Caio Madeira, João Guilherme Sperb e Vitor Venturini

**Repositório:** https://github.com/caiomadeiraacad/Trabalho_IO_2026II/tree/main 

(ANTIGO) https://github.com/caiomadeiraacad/sisop/tree/main

## 0. Resumo

O grupo implementou o núcleo (SSTF, SCAN, polling, interrupção e o sistema de arquivos) e os módulos M1 (cache LRU/FIFO, write-through/write-back) e M6 (alocação encadeada, FAT e indexada). Os 19 testes do núcleo e dos módulos escolhidos passam, e as hipóteses foram registradas antes da execução (`HIPOTESES.md`). Três resultados principais:
(1) o SCAN, por ir sempre até a borda, foi **pior que o FCFS** na carga concentrada (resposta média 33,2 contra 19,8 ms); o SSTF teve a menor resposta média em todas as cargas;
(2) no disco rígido a interrupção gasta ~1% da CPU contra 86% do polling, mas no dispositivo rápido a relação se inverte (0,53% contra 1,12%);
(3) no disco rígido o que custa é o acesso não consecutivo, não o número de acessos: a encadeada faz 41 vezes mais acessos que a FAT e ainda assim leva menos tempo total que a indexada.

## 1. Escopo realizado

| Parte | Situação | Observação |
|---|---|---|
| N1 · Dispositivo (fornecido) | usado | — |
| N2 · Subsistema de E/S (SSTF, SCAN, polling, interrupção) | completo | testes do livro passando (SSTF 236, SCAN 236 e 331 cilindros) |
| N3 · Sistema de arquivos | completo | regras de custo conferidas pelos 8 testes do núcleo |
| N4 · Experimentos X1–X5 e relatório | completo | hipóteses registradas antes de rodar (`HIPOTESES.md`) |
| M1 · Cache de blocos | completo | LRU e FIFO; write-through e write-back; experimento X6 |
| M6 · Alocação em disco | completo | encadeada, FAT e indexada (1 e 2 níveis); experimento X11 |
| Integração (grupos de 4) | não se aplica | grupo de 3 integrantes |
| Bônus flash | não feito | — |

Resultado dos testes automáticos (`python3 executar.py testes`): `Ran 26 tests in 0.006s — OK (skipped=7)`. Os 7 pulados são os módulos que o grupo não escolheu (M2, M3, M4, M5 e integração).

Análises extras, fora dos resultados oficiais (mesmas cargas e parâmetros, só contam o que os CSVs oficiais não mostram): `python3 extras/analise_extra.py`, que grava `extras/resultados_extras.csv`.

## 2. Implementação

### N2 — Subsistema de E/S

**Onde:** `simes/es/escalonadores.py` (função `mais_proxima_a_frente` e classes `SSTF` e `SCAN`) e `simes/es/cpu.py` (função `custo_cpu`).

**Decisões:** o SSTF escolhe com `min()` sobre os índices da fila, usando a distância até a cabeça como chave; como `min()` devolve o primeiro índice em caso de empate, a regra "empate: vence a que chegou antes" sai de graça. A direção devolvida é a do movimento feito (mantida se o alvo está no mesmo cilindro). O SCAN usa a função auxiliar `mais_proxima_a_frente(fila, cabeca, direcao)`, que considera "à frente" toda requisição com `(cilindro − cabeça) × direção ≥ 0` — assim o mesmo cilindro conta como à frente nas duas direções, como pede a regra comum. Sem nada à frente, o SCAN devolve `passar_por = [borda]` (0 ou `max_cilindro`), inverte a direção e escolhe a mais próxima a partir da borda. Polling custa toda a duração do atendimento (`duracao_ms`); interrupção custa `n_blocos × (CUSTO_INTERRUPCAO_MS + CUSTO_COPIA_MS_POR_BLOCO)`.

**Dificuldades:** a diferença entre SCAN e LOOK. O teste do SCAN subindo espera 331 cilindros, isto é, (199 − 53) + (199 − 14): o braço vai até a borda 199 mesmo sem requisição lá. Implementar "inverter na última requisição" daria o LOOK (299 cilindros) e reprovaria o teste. Essa ida à borda explica parte dos resultados do X1.

### N3 — Sistema de arquivos

**Onde:** `simes/arquivos/sistema.py`: `resolver`, os auxiliares `_resolver_pai` e `_alocar_novo`, e `mkdir`, `create`, `open`, `read`, `write`, `seek`, `close` e `unlink`.

**Decisões:**
- **Resolução de caminhos:** `resolver` parte da raiz e, para cada componente, lê o diretório atual (1 leitura via `_ler_diretorio`) e desce para a entrada; por isso `/a/b/c` custa 3 leituras e `/` custa zero. `_resolver_pai` resolve o caminho do pai e lê o pai, o que dá exatamente o mesmo número de leituras do `resolver` do caminho completo, como pedem as regras de custo.
- **Ordem dos acessos:** segue a ordem das regras (leituras de diretório → alocação e seus extras → gravação do novo diretório → gravação do pai). A ordem não muda a contagem, mas muda o tempo do disco (busca e meia volta dependem do bloco anterior).
- **Tabelas de arquivos abertos:** `tabela_global[fcb.id]` guarda uma `EntradaGlobal` por arquivo, com o contador de aberturas; `tabelas_processo[processo][handle]` guarda uma `EntradaProcesso` por abertura, com posição e modo. Dois processos com o mesmo arquivo aberto têm posições independentes e compartilham a entrada global (teste `test_tabelas_compartilhadas`).
- **read/write:** o read é limitado ao tamanho do arquivo e devolve os bytes lidos (0 no fim). O write no modo `'a'` reposiciona no fim antes de gravar; se faltam blocos, chama `alocador.estender` e executa os extras; grava só os blocos que contêm `[posição, posição + n)`, atualiza o tamanho e marca o FCB como sujo. O `close` grava o bloco do pai só se o FCB está sujo.
- **unlink de arquivo aberto:** o unlink tira a entrada do diretório e decrementa `links`; só libera os blocos se `links == 0` **e** o arquivo não está na tabela global. Se estiver aberto, o FCB continua em `self.fcbs` (os reads continuam funcionando) e a liberação acontece no `close` que zera o contador.
- **Erros:** `ENOENT`, `ENOTDIR`, `EEXIST`, `EISDIR` (open ou unlink de diretório), `EBADF` (handle inexistente ou modo incompatível) e `EINVAL` (modo inválido, handle já usado pelo processo, tamanho, quantidade ou posição negativos, operação sobre a raiz). Se o `create` não consegue alocar (`ENOSPC`), o FCB recém-criado é removido de `self.fcbs`, para não deixar um arquivo "fantasma".

**Dificuldades:** acertar o número de leituras de diretório no `create`/`unlink` (é o caminho até o pai, inclusive) e manter o FCB vivo depois do unlink enquanto há aberturas.

### M1 — Cache de blocos

**Onde:** `simes/es/cache.py` (classes `CacheLRU` e `CacheFIFO`).

**Decisões:** a cache é um `OrderedDict` que mapeia bloco → sujo (True/False); o primeiro item é sempre a próxima vítima. Na LRU, todo acesso (acerto, escrita ou inserção) move o bloco para o fim (`move_to_end`). A FIFO herda tudo da LRU e só troca o método `_usar` por um que não faz nada: a ordem passa a ser a de entrada. As duas políticas de escrita colocam o bloco escrito na cache (write-allocate): write-through devolve o próprio bloco para ir ao disco na hora; write-back marca o bloco como sujo e devolve só os sujos expulsos. `sincronizar` devolve os sujos na ordem da cache e os marca como limpos.

**Dificuldades:** o caso em que `inserir(b)` chega para um bloco que já está na cache (uma escrita em write-back aconteceu enquanto a leitura de `b` esperava na fila). A implementação não duplica o bloco nem perde a marca de sujo.

### M6 — Alocação em disco

**Onde:** `simes/arquivos/alocacao.py`: método `_reservar` na classe base `Alocador` e classes `AlocadorEncadeado`, `AlocadorFAT` e `AlocadorIndexado`.

**Decisões:** `_reservar(n)` pega os `n` primeiros blocos livres do bitmap (não precisam ser contíguos) e, sem espaço, soma uma falha e lança `ENOSPC`; os três alocadores usam esse método. **Encadeada:** o cursor fica em `fcb.extra['cursor']`; para chegar ao bloco `i` lê `c+1 .. i−1` se `i > c` e `0 .. i−1` se `i ≤ c`, exatamente como diz o enunciado; `estender` grava o antigo último bloco (novo ponteiro). **FAT:** herda a disposição da encadeada, mas `bloco_fisico` e `estender` não têm extras (a FAT está em memória; `fcb.blocos` faz o papel da corrente da FAT). **Indexada:** 1 bloco de índice até 1.024 blocos de dados, e 1 + ⌈n/1024⌉ acima disso; os índices são reservados antes dos dados; `estender` regrava todos os índices; `bloco_fisico` lê 1 índice, ou 2 no índice de 2 níveis (`indices[0]` e `indices[1 + i // 1024]`); `liberar` devolve dados e índices.

**Dificuldades:** a passagem de 1 para 2 níveis numa extensão (o índice único passa a ser o de 1º nível e entram os de 2º nível) e a decisão de seguir literalmente a regra "`i ≤ c` recomeça do início", que pesa muito nas escritas em modo acréscimo (ver X11 e a seção 5).

## 3. Experimentos

### X1 — Escalonadores sob quatro padrões de carga

**Hipótese:** em todas as cargas, SSTF e SCAN têm deslocamento total e resposta média menores que o FCFS. O ganho é maior onde a fila fica longa: na sequencial (o FCFS alterna entre as duas regiões, a ~3.600 cilindros de distância, e satura: ~16 ms por requisição contra uma chegada a cada ~6 ms) e nas rajadas (50 requisições juntas). Na sequencial, SSTF e SCAN ainda ganham porque atendem em sequência blocos consecutivos do mesmo processo, sem latência rotacional. O SSTF tem a menor resposta média; o SCAN tem a maior espera menor que a do SSTF (mais justo), sobretudo na concentrada, onde o SSTF pode deixar as requisições fora da região quente esperando.

**Fundamentação:** Silberschatz, 10.1.1 e 10.4: o tempo de acesso é dominado pela busca e pela latência rotacional; o FCFS é justo mas não reduz o movimento do braço; o SSTF reduz a busca mas pode causar inanição (10.4.2); o SCAN atende em varredura e limita a espera (10.4.3). No modelo (`parametros.py`), cada busca custa 1 ms + 0,003 ms/cilindro e todo acesso não consecutivo paga 4,17 ms de meia volta. Na carga sequencial, o FCFS alterna entre as regiões dos dois processos (blocos 20.000 e 250.000, ~3.600 cilindros de distância): ~16 ms por requisição contra uma chegada a cada ~6 ms.

**Configuração:** 2.000 requisições de 8 blocos, 70% leituras, chegada média a cada 12 ms (6 ms na sequencial; rajadas = 50 requisições juntas a cada 600 ms); disco rígido, modo interrupção. Varia o escalonador (FCFS, SSTF, SCAN) e a carga; mede deslocamento total, resposta média e no percentil 95, maior espera e vazão.

**Resultados:**

| Carga | Escalonador | Deslocamento (cilindros) | Resposta média (ms) | Resposta p95 (ms) | Maior espera (ms) | Vazão (req/s) |
|---|---|---:|---:|---:|---:|---:|
| sequencial | FCFS | 7.184.093 | 10.241,0 | 19.565,4 | 20.598,1 | 61,5 |
| sequencial | SSTF | 2.336.365 | 17,4 | 32,8 | 37,4 | 167,5 |
| sequencial | SCAN | 2.469.069 | 23,2 | 43,7 | 48,6 | 167,4 |
| aleatória | FCFS | 3.316.472 | 50,1 | 145,1 | 193,5 | 82,5 |
| aleatória | SSTF | 2.631.714 | 21,0 | 48,6 | 116,7 | 82,5 |
| aleatória | SCAN | 3.372.680 | 31,5 | 65,1 | 116,7 | 82,4 |
| concentrada | FCFS | 1.864.164 | 19,8 | 48,6 | 96,0 | 83,8 |
| concentrada | SSTF | 1.613.030 | 15,0 | 37,2 | 130,5 | 83,8 |
| concentrada | SCAN | 3.338.708 | 33,2 | 68,3 | 118,8 | 83,7 |
| rajadas | FCFS | 3.341.490 | 267,0 | 505,3 | 597,3 | 83,5 |
| rajadas | SSTF | 209.811 | 147,5 | 277,7 | 297,0 | 84,4 |
| rajadas | SCAN | 199.955 | 148,6 | 278,7 | 285,4 | 84,4 |

Análise extra (`extras/resultados_extras.csv`): o SCAN fez 493 idas à borda na sequencial, 674 na aleatória, 667 na concentrada e 39 nas rajadas. Na sequencial, 65,7% dos atendimentos do SSTF e 69,7% dos do SCAN não pagaram meia volta (bloco seguinte ao último transferido); no FCFS, 0%.

**Evidências:** `resultados/es.csv` (linhas com experimento=X1); `graficos/X1_resposta_media_ms.png`; `graficos/X1_espera_max_ms.png`; `graficos/X1_deslocamento_total.png`; análise extra em `extras/resultados_extras.csv` (analise=X1_sequencia).

**Análise:** o SSTF teve a menor resposta média nas quatro cargas e menos deslocamento que o FCFS em todas — essa parte da hipótese se confirmou. O SCAN, porém, **não** ficou sempre melhor que o FCFS: na concentrada teve resposta média de 33,2 ms contra 19,8 ms do FCFS, e quase o dobro do deslocamento (3,34 milhões contra 1,86 milhão de cilindros); na aleatória o deslocamento também foi maior que o do FCFS (3,37 contra 3,32 milhões), embora a resposta tenha sido menor. A causa é a regra do SCAN implementada (e cobrada pelo teste do livro): sem requisições à frente, o braço vai até a borda. Na concentrada, 80% das requisições estão nos primeiros ~1.000 cilindros, e o FCFS já é barato (utilização estimada em ~0,69 a partir do deslocamento médio de 932 cilindros: 1 + 932 × 0,003 + 4,17 + 8 × 0,04 ≈ 8,3 ms por requisição, para uma chegada a cada 12 ms); a fila é curta, então o SCAN quase sempre "esgota" as requisições à frente e viaja até o cilindro 4.999 e de volta — ~4.000 cilindros, ~13 ms em cada sentido — 667 vezes. Na prática o SCAN transforma uma carga concentrada numa carga com o deslocamento de uma aleatória (~1.670 cilindros por requisição). Esse é o motivo de existirem LOOK e C-LOOK (10.4.5): inverter na última requisição em vez da borda. O livro observa que SCAN e C-SCAN rendem melhor sob carga pesada (10.4.6) — e os dados mostram isso: nas rajadas, com 50 requisições na fila, o SCAN teve o menor deslocamento (199.955) e resposta igual à do SSTF, e o custo da ida à borda se dilui. Na sequencial, FCFS satura (vazão 61,5 req/s contra 167 req/s de chegada) e a resposta média chega a 10 s; SSTF e SCAN atendem em sequência várias requisições do mesmo processo, que pegam o bloco seguinte e não pagam a meia volta (65,7% e 69,7% dos atendimentos), e acompanham a chegada. Uma explicação possível para o SCAN ficar atrás do SSTF na sequencial seria perder a sequência ao varrer para baixo; a análise extra a descarta: ele até atende mais em sequência; o que pesa são as 493 idas à borda. Quanto à justiça: na concentrada, o SSTF tem a menor média e o menor p95, mas a **maior** espera (130,5 ms, contra 96,0 ms do FCFS): é a assinatura da inanição — requisições distantes da região quente ficam para depois enquanto chegam requisições próximas. O SCAN teve espera máxima menor que o SSTF na concentrada e nas rajadas, como previsto, mas não na sequencial (48,6 contra 37,4 ms), de novo por causa das idas à borda. A inanição aparece de forma moderada porque a carga é leve (a fila esvazia com frequência); o X7 (M2, não escolhido) a mostra sob carga crescente.

**Veredito:** PARCIALMENTE CONFIRMADA

### X2 — Polling × interrupção conforme o dispositivo

**Hipótese:** no disco rígido, a interrupção gasta muito menos CPU que o polling (polling = toda a duração do atendimento, ~10 ms por requisição aleatória; interrupção = 8 × 0,017 = 0,136 ms). No dispositivo rápido a relação se inverte: o atendimento de 8 blocos leva 8 × 0,008 = 0,064 ms, menos que as 8 interrupções (0,136 ms), então o polling gasta menos CPU.

**Fundamentação:** Silberschatz, 13.2.1 (polling: espera ocupada testando o registrador de estado) e 13.2.2 (interrupções: a CPU é avisada quando o dispositivo termina). Regras de `cpu.py`: polling custa `duracao_ms`; interrupção custa `n_blocos × (0,015 + 0,002)` ms. O polling só desperdiça CPU se o dispositivo demora; a interrupção tem um custo fixo por bloco, independente da velocidade do dispositivo.

**Configuração:** FCFS; cargas aleatória e sequencial (2.000 requisições de 8 blocos); disco rígido × dispositivo rápido (sem busca nem rotação, 0,008 ms por bloco). Mede `cpu_es_pct` = 100 × (tempo de CPU com E/S) / (instante em que termina a última requisição).

**Resultados:**

| Dispositivo | Carga | Polling (% CPU) | Interrupção (% CPU) | Resposta média (ms) |
|---|---|---:|---:|---:|
| disco rígido | aleatória | 86,28 | 1,12 | 50,1 |
| disco rígido | sequencial | 100,00 | 0,84 | 10.241,0 |
| rápido | aleatória | 0,53 | 1,12 | 0,064 |
| rápido | sequencial | 1,07 | 2,28 | 0,064 |

Em tempo absoluto, a interrupção gastou sempre 272 ms de CPU (2.000 × 0,136 ms); o polling gastou 128 ms no dispositivo rápido (2.000 × 0,064 ms).

**Evidências:** `resultados/es.csv` (experimento=X2); `graficos/X2_cpu.png`.

**Análise:** os números saem diretamente das regras do modelo. No disco rígido, o polling consome a CPU durante todo o tempo em que o disco trabalha, então `cpu_es_pct` com polling é a própria utilização do disco: 86% na aleatória e 100% na sequencial, em que o FCFS satura. A interrupção custa 0,136 ms por requisição, ~77 vezes menos que os ~10,5 ms de um atendimento aleatório. No dispositivo rápido, um atendimento (0,064 ms) é mais curto que o tratamento das 8 interrupções com cópia (0,136 ms), e o polling passa a gastar menos da metade da CPU da interrupção. A regra geral sai das fórmulas: o polling vence quando o atendimento de n blocos leva menos que n × 0,017 ms, ou seja, quando o dispositivo não tem busca nem rotação e transfere um bloco em menos de 0,017 ms. É o caso do rápido (0,008 ms por bloco) e nunca o do disco rígido (0,04 ms por bloco, mais busca e meia volta). Uma sutileza do indicador: na sequencial do disco rígido a interrupção aparece com 0,84%, menos que os 1,12% da aleatória, embora o tempo de CPU seja o mesmo (272 ms); o denominador é que cresce, porque o FCFS saturado termina a carga em 32,5 s em vez de 24,3 s. Comparar `cpu_es_pct` entre configurações com durações diferentes exige esse cuidado.

**Veredito:** CONFIRMADA

### X3 — Acesso sequencial × direto

**Hipótese:** os acessos por read/write são parecidos nas duas cargas (~1 bloco por operação de 4 KiB), mas o tempo por operação é muito maior no banco de dados (acesso direto: cada read/write paga busca + meia volta, ~5 ms) que no compilador (acesso sequencial: os reads seguintes de um mesmo arquivo pegam o bloco seguinte e pagam só a transferência, 0,04 ms).

**Fundamentação:** Silberschatz, 11.2.1 e 11.2.2 (acesso sequencial × direto) e 12.6 (desempenho). No modelo, um acesso ao bloco seguinte ao último transferido não paga latência rotacional (`disco.py`); qualquer outro paga 4,17 ms e, se mudar de cilindro, a busca.

**Configuração:** carga `compilador` (55 fontes e cabeçalhos de 1 a 64 KiB lidos inteiros em blocos de 4 KiB, em 3 compilações, gerando objetos) × carga `banco_dados` (tabela de 64 MiB com 3.000 transações em posições aleatórias: 80% leituras de 4 KiB, 20% escritas de 4 KiB + 512 B no log em modo acréscimo). Alocação contígua. Mede acessos e tempo médio por operação.

**Resultados:**

| Operação | compilador: n | acessos/op | tempo/op (ms) | banco: n | acessos/op | tempo/op (ms) |
|---|---:|---:|---:|---:|---:|---:|
| open | 600 | 3,00 | 8,20 | 2 | 2,00 | 4,25 |
| read | 1.719 | 1,00 | 1,48 | 2.405 | 1,00 | 5,49 |
| write | 726 | 1,00 | 0,91 | 1.190 | 1,00 | 5,54 |
| create | 175 | 4,00 | 11,95 | 2 | 3,00 | 8,46 |
| close | 600 | 0,20 | 1,05 | 2 | 1,00 | 4,84 |
| unlink | 80 | 4,00 | 13,69 | — | — | — |
| seek | — | — | — | 3.000 | 0,00 | 0,00 |
| **todas** | 3.904 | 1,38 | 3,07 | 6.602 | 0,55 | 3,01 |

Análise extra (`extras/resultados_extras.csv`): no compilador, o primeiro read de cada abertura custa em média 5,18 ms (480 reads) e os reads seguintes 0,050 ms (1.239 reads).

**Evidências:** `resultados/arquivos_por_operacao.csv` e `resultados/arquivos.csv` (experimento=X3); `graficos/X3_tempo_por_operacao.png`; análise extra em `extras/resultados_extras.csv` (analise=X3_compilador).

**Análise:** read e write fazem exatamente 1 acesso nas duas cargas, porque são de 4 KiB alinhados e a alocação contígua não tem acessos extras. O tempo é que muda: no banco, cada read ou write cai numa posição aleatória de uma tabela que ocupa 256 cilindros, e paga busca (1 ms + até 0,77 ms) + meia volta (4,17 ms) + transferência (0,04 ms) ≈ 5,5 ms — os 5,49 e 5,54 ms medidos. No compilador, a análise extra separa os dois casos: o primeiro read de cada arquivo paga a busca e a meia volta (5,18 ms), e os seguintes pegam o bloco seguinte e custam ~0,05 ms (0,04 ms de transferência, mais a busca mínima quando o arquivo cruza um cilindro). A média de 1,48 ms resulta de muitos arquivos pequenos: cabeçalhos de 1 a 8 KiB têm 1 ou 2 reads, e o primeiro domina. O que a hipótese não previu é que a **média geral** ficaria praticamente igual (3,07 contra 3,01 ms por operação). Os dois lados se compensam: no banco, 3.000 seeks custam zero e diluem a média; no compilador, open, create e unlink custam vários acessos de diretório (o caminho `/proj/src/...` tem 3 diretórios) e cada um paga meia volta. Isso aparece no próprio open: abrir `/proj/src/x.c` lê os blocos 0, 1 e 2 (raiz, `/proj`, `/proj/src`), que são consecutivos e pagam uma só meia volta; abrir `/proj/include/h.h` lê 0, 1 e 3 e paga duas. O tempo total, que é o que o usuário sente, mostra a diferença real: 19,8 s no banco contra 12,0 s no compilador.

**Veredito:** CONFIRMADA

### X4 — Custo de resolver caminhos conforme a profundidade

**Hipótese:** os acessos por open crescem linearmente: profundidade d custa d + 1 leituras de diretório. O tempo por open cresce bem menos que linearmente: os diretórios foram criados em sequência e, com alocação contígua, ficam em blocos consecutivos, então só a primeira leitura do open paga a latência rotacional; as demais pagam só a transferência.

**Fundamentação:** Silberschatz, 11.3.4 (diretórios em árvore e nomes de caminho) e 12.3 (implementação de diretórios): resolver um caminho exige ler cada diretório do caminho. Regra de custo de `sistema.py`: `resolver("/a/b/c")` lê `/`, `/a` e `/a/b`. Modelo do disco: bloco seguinte ao último transferido não paga meia volta.

**Configuração:** para d = 1 a 10, cria a cadeia `/n1/.../nd`, um arquivo `f.txt` de 4 KiB e faz 20 vezes open + read + close. Alocação contígua. Mede acessos e tempo por open.

**Resultados:**

| Profundidade d | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| acessos por open | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 |
| tempo por open (ms) | 4,25 | 4,29 | 4,33 | 4,37 | 4,41 | 4,45 | 4,49 | 4,53 | 4,57 | 4,61 |

O read seguinte custa 1 acesso e 0,04 ms em todas as profundidades.

**Evidências:** `resultados/arquivos_por_operacao.csv` (experimento=X4, operacao=open); `graficos/X4_open_por_profundidade.png`.

**Análise:** os acessos seguem exatamente d + 1 (a raiz e os d diretórios). O tempo segue exatamente 4,17 + 0,04 × (d + 1) ms: a raiz está no bloco 0 e os diretórios `n1` a `nd` foram alocados em sequência nos blocos 1 a d, então o open lê 0, 1, ..., d em ordem; só a leitura do bloco 0 paga a meia volta (o acesso anterior foi o read do arquivo), e cada uma das outras paga só 0,04 ms de transferência. Pela mesma razão, o read do arquivo (bloco d + 1, logo depois do último diretório) custa só 0,04 ms. Assim, dobrar a profundidade dobra os acessos, mas aumenta o tempo do open em menos de 10%. O resultado depende da organização: diretórios espalhados pelo disco pagariam busca e meia volta a cada nível (como no X3, em que `/proj/include` não é vizinho de `/proj` e o open paga duas meias voltas). Sistemas reais fazem os dois: agrupam metadados perto uns dos outros e guardam os nomes já resolvidos na memória (dcache, seção 4), e aí o custo do open quase não depende da profundidade.

**Veredito:** CONFIRMADA

### X5 — Tabelas de arquivos abertos com vários processos

**Hipótese:** a tabela global fica menor que a soma das tabelas por processo, porque há uma entrada global por arquivo e uma entrada por processo por abertura: com 8 processos abrindo 3 páginas cada (24 aberturas) entre 12 páginas, a soma das tabelas por processo chega a 24, a tabela por processo a 3, a global a no máximo 12, e o contador de alguma página passa de 1 (vários processos com a mesma página aberta).

**Fundamentação:** Silberschatz, 11.1.2 (tabela de arquivos abertos por processo, com o ponteiro de posição, e tabela do sistema, com o contador de aberturas) e 12.2 (estruturas em memória).

**Configuração:** servidor web: 12 páginas de 8 a 96 KiB; 8 processos; 40 rodadas em que cada processo abre 3 páginas distintas, lê todas em blocos de 16 KiB e fecha. Mede os tamanhos máximos das tabelas e o contador de aberturas.

**Resultados:**

| Indicador | Valor |
|---|---:|
| máximo da tabela global (entradas) | 12 |
| máximo de uma tabela por processo (entradas) | 3 |
| máximo da soma das tabelas por processo (entradas) | 24 |
| maior contador de aberturas de um arquivo | 6 |
| open: acessos / tempo médio | 2,00 / 4,27 ms |
| read de 16 KiB: acessos / tempo médio | 3,65 / 1,18 ms |
| close: acessos | 0 |

**Evidências:** `resultados/arquivos.csv` e `resultados/arquivos_por_operacao.csv` (experimento=X5); `graficos/X5_tabelas.png`.

**Análise:** com 24 aberturas simultâneas, a soma das tabelas por processo chegou a 24 entradas, mas a tabela global nunca passou de 12 — o número de páginas distintas. Numa mesma rodada, uma página chegou a estar aberta por 6 processos ao mesmo tempo (contador 6): os metadados ficam numa entrada só, e cada processo guarda apenas sua posição e modo. É a divisão do Silberschatz: o que é do arquivo (FCB, contador) fica no nível do sistema; o que é da abertura (posição) fica no processo. O contador é o que permite saber quando a entrada global pode sair e, no N3, quando um arquivo removido com unlink pode ter os blocos liberados. O close não custa acesso porque os arquivos só foram lidos (FCB limpo). O read de 16 KiB faz 3,65 acessos em média (4 blocos, menos no último pedaço de cada página), mas custa só 1,18 ms porque os 4 blocos são consecutivos e vão numa única requisição ao disco.

**Veredito:** CONFIRMADA

### X6 — Cache de blocos (M1)

**Hipótese:** a taxa de acerto cresce com a capacidade e satura quando a cache comporta todos os blocos distintos tocados pela carga (estimativa: ~1.000 dos 4.000 blocos aparecem em 3.000 requisições Zipf); o teto fica perto de 60–70%, limitado pelas faltas compulsórias. LRU ≥ FIFO nas capacidades pequenas; nas grandes as duas convergem (sem expulsões, a política não importa). Write-back faz menos escritas físicas que write-through (regravações do mesmo bloco se juntam), mas perde blocos na queda de energia (write-through perde 0); a perda cresce com a capacidade, porque menos blocos sujos são expulsos (e gravados) antes da queda.

**Fundamentação:** Silberschatz, 13.4.3 (caching) e 12.6.2 (buffer cache e page cache; escrita síncrona × assíncrona); a substituição LRU explora a localidade temporal, a FIFO a ignora. Regras de `cache.py` e do simulador: acerto custa 0,001 ms por bloco; write-back grava os sujos na expulsão e a cada 5 s (`INTERVALO_SYNC_MS`).

**Configuração:** carga `reuso` (3.000 requisições de 1 bloco, chegada a cada 8 ms, 65% leituras, blocos sorteados por Zipf entre 4.000); FCFS, disco rígido. Varia a política (LRU, FIFO), a capacidade (64 a 2.048 blocos) e a escrita (write-through, write-back); queda de energia simulada no instante da requisição do meio (11.733 ms). Linha de base sem cache.

**Resultados:**

Taxa de acerto das leituras (%):

| Capacidade (blocos) | LRU write-through | LRU write-back | FIFO write-through | FIFO write-back |
|---:|---:|---:|---:|---:|
| 64 | 39,64 | 39,64 | 31,30 | 33,09 |
| 128 | 48,85 | 49,10 | 42,56 | 43,89 |
| 256 | 57,75 | 57,70 | 53,20 | 53,30 |
| 512 | 64,19 | 64,25 | 60,56 | 60,10 |
| 1.024 | 67,06 | 67,01 | 67,06 | 67,01 |
| 2.048 | 67,06 | 67,01 | 67,06 | 67,01 |

LRU, write-through × write-back (sem cache: 1.045 escritas físicas, resposta média 3.500,0 ms, maior espera 6.936,3 ms):

| Capacidade | Escritas físicas WT | Escritas físicas WB | Perdidos na queda WT | Perdidos na queda WB | Resposta média WT (ms) | Resposta média WB (ms) | Maior espera WT (ms) | Maior espera WB (ms) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 64 | 1.045 | 715 | 0 | 28 | 74,7 | 23,4 | 257,8 | 418,4 |
| 128 | 1.045 | 630 | 0 | 51 | 33,4 | 26,2 | 158,0 | 690,2 |
| 256 | 1.045 | 543 | 0 | 55 | 22,0 | 47,6 | 151,8 | 1.271,1 |
| 512 | 1.045 | 541 | 0 | 55 | 18,2 | 45,4 | 151,8 | 1.416,8 |
| 1.024 | 1.045 | 541 | 0 | 55 | 16,9 | 38,9 | 151,8 | 1.416,8 |

Da própria carga (`cargas/es_reuso.txt`): 992 blocos distintos; 1.955 leituras e 1.045 escritas (469 blocos distintos escritos). Com cache infinita, 67,16% das leituras encontram o bloco já visto antes. Análise extra: com LRU de 512 blocos em write-back, cada sync gravou 143, 139, 129 e 130 blocos de uma vez.

**Evidências:** `resultados/es.csv` (experimento=X6); `graficos/X6_acerto.png`; `graficos/X6_escrita.png`; análise extra em `extras/resultados_extras.csv` (analise=X6_sync).

**Análise:** todas as previsões se confirmaram, e com números próximos dos estimados. A carga toca 992 blocos distintos; a partir de 1.024 blocos de capacidade nada é expulso, e a taxa satura em 67,06%, a 0,1 ponto do teto calculado direto da carga (67,16%). O que falta para 100% são as faltas compulsórias (primeira referência a cada bloco); a pequena diferença vem de leituras do mesmo bloco que chegam enquanto a primeira falta ainda está na fila — o bloco só entra na cache quando o disco termina. Com cache grande, LRU e FIFO dão resultado idêntico: sem expulsões, a política de substituição não é usada. Nas capacidades pequenas, a LRU ganha até 8,3 pontos (64 blocos) porque, numa distribuição Zipf, os blocos mais acessados são justamente os acessados mais recentemente; a FIFO expulsa um bloco popular só porque ele entrou cedo. O write-back cortou as escritas físicas de 1.045 para 541 (−48%): regravações do mesmo bloco entre dois syncs viram uma só gravação. São mais que os 469 blocos distintos escritos porque um bloco sujo de novo depois de um sync é gravado outra vez. O preço é a perda na queda de energia: até 55 blocos sujos com write-back, contra 0 com write-through; a perda cresce com a capacidade e satura, porque numa cache pequena os sujos são expulsos (e gravados) antes da queda e numa grande o limite passa a ser o que se escreve entre dois syncs. Um resultado **não previsto**: com capacidade ≥ 256, o write-back teve resposta média **pior** que o write-through (45,4 contra 18,2 ms em 512) e espera máxima de 1,4 s. A análise extra mostra a causa: cada sync despeja ~130–140 gravações de uma vez na fila FCFS, ~1,4 s de trabalho do disco, e as leituras que chegam nesse intervalo esperam atrás delas. As escritas do usuário ficam mais rápidas (terminam na cache), mas as leituras pioram na cauda. Sem cache, a carga satura o disco (resposta média de 3,5 s); com qualquer cache, deixa de saturar.

**Veredito:** CONFIRMADA

### X11 — Métodos de alocação (M6)

**Hipótese:** Contígua: menor custo por acesso (endereço direto), mas a fragmentação externa provoca realocações nas extensões e pode provocar falhas de alocação mesmo com espaço livre. Encadeada: sem falhas nem realocações, mas o acesso direto (seeks aleatórios nos arquivos grandes) percorre a corrente e explode o número de acessos. FAT: mesma disposição da encadeada sem os acessos extras — menos acessos por operação entre as quatro, mas tempo maior que a contígua, porque os blocos ficam espalhados (descontinuidades > 0). Indexada: +1 leitura de índice por bloco acessado e escritas de índice em create/extensão; acessos por operação intermediários.

**Fundamentação:** Silberschatz, 12.4.1 (contígua: acesso direto simples, fragmentação externa, dificuldade para crescer), 12.4.2 (encadeada: sem fragmentação externa, acesso direto ineficiente; FAT como variação com a tabela em memória), 12.4.3 (indexada: acesso direto sem fragmentação externa, ao custo do bloco de índice) e 12.5.1 (bitmap). Regras de `alocacao.py`.

**Configuração:** partição de 20.000 blocos; carga `alocacao`: cria arquivos de 1 a 256 blocos até 70% de ocupação, apaga 40% deles, cria até 85%, acrescenta de 2 a 32 blocos em 60 arquivos (modo `'a'`, escritas de 4 KiB), e nos 5 maiores faz 100 leituras em posições aleatórias e uma leitura sequencial completa em pedaços de 64 KiB. Varia o alocador.

**Resultados:**

| Indicador | contígua | encadeada | FAT | indexada |
|---|---:|---:|---:|---:|
| acessos por operação | 7,35 | 77,52 | 1,90 | 4,29 |
| tempo médio por operação (ms) | 34,55 | 12,73 | 4,01 | 14,32 |
| tempo total (s) | 85,3 | 31,4 | 9,9 | 35,3 |
| read: acessos / ms | 3,04 / 4,41 | 74,91 / 6,40 | 3,06 / 4,43 | 6,12 / 18,98 |
| write: acessos / ms | 15,10 / 77,98 | 142,86 / 24,47 | 2,00 / 4,66 | 5,00 / 19,97 |
| create: acessos | 3 | 3 | 3 | 7 |
| falhas de alocação (ENOSPC) | 113 | 0 | 0 | 0 |
| realocações | 59 | 0 | 0 | 0 |
| blocos livres no fim | 2.052 | 1.939 | 1.939 | 1.805 |
| segmentos livres / maior segmento | 50 / 154 | 1 / 1.939 | 1 / 1.939 | 1 / 1.805 |
| descontinuidades médias por arquivo | 0,00 | 0,64 | 0,64 | 0,65 |

Análise extra: na encadeada, com a regra do enunciado ("`i ≤ cursor` recomeça do início"), o write custa 142,9 acessos; numa variante em que reacessar o próprio bloco do cursor não lê nada, custaria 10,4.

**Evidências:** `resultados/arquivos.csv` e `resultados/arquivos_por_operacao.csv` (experimento=X11); `graficos/X11_alocacao.png`; `graficos/X11_fragmentacao.png`; análise extra em `extras/resultados_extras.csv` (analise=X11_encadeada).

**Análise:** **Contígua:** reads baratos (3,04 acessos e 4,41 ms, endereço direto), mas a fragmentação externa apareceu com força: no fim sobraram 2.052 blocos livres em 50 buracos, o maior com 154 blocos, e 113 escritas de acréscimo falharam com ENOSPC — havia espaço, mas não contíguo. As 59 extensões que conseguiram espaço realocaram o arquivo inteiro, lendo cada bloco antigo e gravando no novo; como leituras e gravações se alternam entre regiões diferentes, cada acesso paga busca e meia volta, e o write médio custou 78 ms. Por isso a contígua teve o **maior tempo total** (85,3 s). **Encadeada:** sem falhas nem realocações, mas o acesso direto é desastroso em acessos: 74,9 por read, porque chegar ao bloco i exige ler os i anteriores. No write, o custo de 142,9 acessos vem da regra literal do cursor: cada escrita de 4 KiB em modo acréscimo começa no meio do último bloco (os tamanhos não são múltiplos de 4 KiB), que é exatamente o bloco do cursor (`i = c`), e a regra manda recomeçar a corrente do início; a análise extra mostra que sem isso o write custaria 10,4 acessos. O tempo, porém, não acompanha os acessos (6,4 ms por read): os blocos da corrente estão quase todos em sequência no disco (0,64 descontinuidade por arquivo), e no modelo cada leitura do bloco seguinte custa só 0,04 ms. **FAT:** a mesma disposição da encadeada sem ler ponteiros no disco: menos acessos (1,90) e menor tempo total (9,9 s) entre os quatro. A hipótese errou aqui: previ a FAT mais lenta que a contígua, mas a contígua pagou as realocações; nos reads as duas empatam (4,43 contra 4,41 ms), porque os arquivos da FAT ficaram quase contíguos — a partição começa vazia e os "primeiros blocos livres" são vizinhos. **Indexada:** acessos intermediários (4,29), como previsto, mas tempo alto (19 ms por read). Para cada bloco de dados o sistema lê o bloco de índice; numa leitura de 64 KiB são 16 leituras do **mesmo** bloco de índice, e o modelo cobra meia volta em cada uma (reler um bloco não é "o bloco seguinte"). Ela também gasta espaço: 134 blocos a mais de índice (1.805 livres contra 1.939). A lição geral: no disco rígido o que custa é a descontinuidade, não o número de acessos — a encadeada faz 12 vezes mais acessos por read que a indexada e é 3 vezes mais rápida.

**Veredito:** PARCIALMENTE CONFIRMADA

## 4. Relação com sistemas reais

**Escalonamento de disco (X1).** No Linux, o escalonador é escolhido por dispositivo entre `mq-deadline`, `bfq`, `kyber` e `none`. O `mq-deadline` dá a cada requisição um prazo (`read_expire`, `write_expire`) e atende lotes de uma mesma direção de dados em ordem crescente de setor (`fifo_batch`), preferindo leituras a escritas (`writes_starved`). Ele nunca vai até a borda: ordena em sentido crescente e volta, como um C-LOOK — exatamente o que evitaria o problema do SCAN na carga concentrada. Os prazos (500 ms e 5 s, segundo `parametros.py`) atacam a inanição que o SSTF mostrou na maior espera. O `bfq` dá a cada processo um orçamento de setores e divide a banda proporcionalmente a pesos, favorecendo aplicações interativas; ele troca um pouco de vazão por latência, a mesma tensão entre média e justiça do X1. Em SSDs NVMe é comum usar `none`: sem busca nem rotação, reordenar não traz ganho, como no dispositivo rápido do X2, em que a resposta foi 0,064 ms independentemente da ordem. No Windows e no macOS o escalonamento fino fica, em boa parte, com o próprio disco (filas de comandos como o NCQ dos discos SATA, que reordenam dentro do firmware), algo que o simulador não modela.

**Polling × interrupção (X2).** O resultado do dispositivo rápido é o argumento do polling em armazenamento moderno: no Linux, o `io_uring` pode ser configurado para E/S com polling (`IORING_SETUP_IOPOLL`), em que a aplicação faz espera ocupada pela conclusão em vez de receber uma interrupção; drivers em espaço de usuário como o SPDK operam só com polling. Para discos rígidos isso não faz sentido, como mostram os 86% de CPU do polling no X2. O caminho intermediário (o DMA do M3, uma interrupção por requisição, e a agregação de interrupções das controladoras NVMe) reduz o custo por bloco que penalizou a interrupção no dispositivo rápido.

**Cache e gravação periódica (X6).** O cache de páginas do Linux é write-back: threads de flush acordam a cada `dirty_writeback_centisecs` (500 centésimos, ou seja, 5 s — o mesmo `INTERVALO_SYNC_MS` do simulador) e gravam os dados sujos há mais de `dirty_expire_centisecs`. Há uma diferença importante: o Linux não despeja todos os sujos de uma vez, só os "velhos", e o `mq-deadline` prioriza leituras — o que evita o efeito do X6, em que cada sync jogou ~140 gravações na frente das leituras e levou a espera máxima a 1,4 s. O Windows faz algo parecido: o lazy writer do Cache Manager roda a cada segundo e enfileira um oitavo das páginas sujas, espalhando a gravação; com `FILE_FLAG_WRITE_THROUGH`, os dados continuam indo para a cache mas são gravados na hora, como o write-through do M1 (write-allocate). A perda de dados na queda também existe em mais de um nível: no macOS, `fsync()` leva os dados até o disco, mas o disco pode mantê-los na cache interna; para garantir que cheguem ao meio persistente é preciso `fcntl(F_FULLFSYNC)`. Quanto à substituição, o Linux não usa LRU pura (atualizar a ordem a cada acesso é caro); usa aproximações, e as versões recentes oferecem o Multi-Gen LRU, que agrupa páginas em gerações de recência — a ideia do X6 (recência importa muito numa distribuição Zipf) com custo menor.

**Diretórios e tabelas de arquivos abertos (X3–X5).** O custo de d + 1 leituras por open do X4 só existe com cache fria: o Linux mantém o dcache, que guarda os nomes já resolvidos, e a resolução de caminhos percorre a árvore de dentries na memória sem ler o disco. A estrutura de tabelas do X5 existe no Linux com uma diferença: cada `open()` cria uma *open file description* na tabela de arquivos abertos do sistema, com a posição e os flags; o descritor do processo aponta para ela, e ela pode ser compartilhada entre processos depois de um `fork()`. O papel da "entrada por arquivo com contador" do Silberschatz fica com o inode em memória. O unlink de arquivo aberto do N3 é a semântica do Unix (arquivos temporários são criados e removidos logo em seguida, ainda abertos). No Windows, `DeleteFile` marca o arquivo para remoção, que só acontece quando o último handle é fechado — mas falha se outro handle foi aberto sem `FILE_SHARE_DELETE`.

**Alocação (X11).** Nenhum sistema atual usa a contígua pura nem a encadeada pura. O ext2/ext3 usava o esquema indexado do M6: 12 ponteiros diretos no inode e blocos indiretos de 1.024 ponteiros (com blocos de 4 KiB), duplos e triplos. O ext4 trocou isso por extents — trechos contíguos descritos por (início, tamanho), em que 1.000 blocos seguidos viram uma só entrada —, ficando com as vantagens da contígua sem exigir que o arquivo inteiro seja contíguo. NTFS (runs na MFT) e APFS (extents, metadados copy-on-write) seguem a mesma ideia. A FAT continua nos pendrives e cartões (FAT32/exFAT) pela simplicidade e compatibilidade; o exFAT acrescentou um bitmap de alocação. O resultado do X11 explica a escolha: a FAT ganhou no simulador porque a tabela está inteira na memória, o que é viável em pendrives pequenos, mas não escala para discos grandes. Os ponteiros diretos no inode resolvem justamente o problema que a indexada do M6 teve com arquivos pequenos: eles dispensam o bloco de índice extra.

## 5. Limitações do simulador

- **Sem cache de metadados:** diretórios e blocos de índice são lidos do disco a cada uso. Isso infla o custo do open (X3, X4) e, principalmente, o da indexada (X11), que relê o mesmo bloco de índice 16 vezes numa leitura de 64 KiB. Sistemas reais mantêm inodes, dentries e blocos indiretos em memória; a ordem dos alocadores por tempo seria outra.
- **Latência rotacional fixa:** todo acesso não consecutivo paga exatamente meia volta (4,17 ms), inclusive reler o bloco que acabou de ser lido; e todo acesso ao bloco seguinte não paga nada, mesmo quando há outras operações no meio. Isso faz a encadeada parecer barata em tempo quando seus blocos estão em sequência, e a indexada cara.
- **Busca linear na distância:** buscas curtas reais crescem mais devagar (aceleração e assentamento do braço). Isso exagera o custo das idas à borda do SCAN no X1.
- **Sync em rajada e fila FCFS no X6:** o simulador grava todos os sujos a cada 5 s, na mesma fila e sem prioridade para leituras. O efeito negativo do write-back na espera das leituras é, em boa parte, do modelo; Linux e Windows espalham as gravações e priorizam leituras.
- **Regra do cursor da encadeada:** "`i ≤ c` recomeça do início" pune o acréscimo de escritas não alinhadas (142,9 contra 10,4 acessos por write). Drivers reais guardam o último cluster no handle. Seguimos a regra literal porque ela é parte do modelo comum a todos os grupos.
- **Custo de CPU simplificado:** o polling ocupa 100% do atendimento e a interrupção custa o mesmo para qualquer dispositivo; não há agregação de interrupções. O indicador `cpu_es_pct` depende da duração total da simulação (X2).
- **Uma só execução por configuração**, com sementes fixas: não há variância nem intervalo de confiança. Diferenças pequenas (SSTF × SCAN nas rajadas, 147,5 × 148,6 ms) não devem ser lidas como significativas.
- **Modelo de arquivos:** um diretório ocupa sempre 1 bloco; não há journaling nem consistência após falha; os metadados só são gravados no close.

## 6. Conclusões

1. Reordenar requisições só compensa quando há fila e busca. O SSTF teve a menor resposta média em todas as cargas, ao custo da maior espera na concentrada (inanição). O SCAN "de livro", que sempre vai até a borda, foi pior que o FCFS na carga concentrada e leve — razão prática para LOOK/C-LOOK e para o `mq-deadline` do Linux.
2. A escolha entre polling e interrupção depende da razão entre o tempo do dispositivo e o custo da interrupção: no disco rígido a interrupção gastou 1,1% de CPU contra 86% do polling; no dispositivo rápido, o polling gastou menos da metade.
3. No disco rígido, o que custa é a descontinuidade, não o número de acessos: reads seguintes custam 0,05 ms contra 5,2 ms do primeiro (X3); 11 leituras de diretório consecutivas custam quase o mesmo que 2 (X4); nos reads, a encadeada faz 12 vezes mais acessos que a indexada e é 3 vezes mais rápida (X11).
4. A cache satura quando cabe o conjunto de blocos realmente usado (992 blocos, 67% de acerto, limite das faltas compulsórias); a LRU supera a FIFO em até 8 pontos nas capacidades pequenas. O write-back corta 48% das escritas físicas, mas expõe até 55 blocos a uma queda de energia e, com sync em rajada, piora a cauda das leituras.
5. Nenhum método de alocação ganha em tudo: a contígua tem os reads mais baratos, mas sofre fragmentação externa (113 falhas com 2.052 blocos livres) e realocações caras; a encadeada não fragmenta, mas não serve para acesso direto; a FAT foi a melhor nesta carga por manter os ponteiros na memória; a indexada paga o índice a cada acesso quando ele não fica em cache.

## 7. Referências

- SILBERSCHATZ, A.; GALVIN, P. B.; GAGNE, G. *Operating System Concepts*. 9. ed. Wiley, 2013. Seções 10.1, 10.4, 11.1–11.3, 12.2–12.6, 13.2 e 13.4.
- Linux kernel documentation. *Deadline IO scheduler tunables*. https://docs.kernel.org/block/deadline-iosched.html
- Linux kernel documentation. *BFQ (Budget Fair Queueing)*. https://docs.kernel.org/block/bfq-iosched.html
- Linux kernel documentation. *Documentation for /proc/sys/vm/* (`dirty_writeback_centisecs`, `dirty_expire_centisecs`). https://docs.kernel.org/6.8/admin-guide/sysctl/vm.html
- Linux kernel documentation. *Multi-Gen LRU*. https://docs.kernel.org/mm/multigen_lru.html
- Linux kernel documentation. *Path walking and name lookup locking* (dcache). https://www.kernel.org/doc/Documentation/filesystems/path-lookup.txt
- Linux kernel documentation. *ext4: The Contents of inode.i_block* (mapa direto/indireto e extents). https://docs.kernel.org/7.1/filesystems/ext4/ifork.html e https://kernel.org/doc/Documentation/filesystems/ext4/ifork.rst
- Linux man-pages. *open(2)* (open file description). https://man7.org/linux/man-pages/man2/open.2.html
- Oracle Linux Blog. *An Introduction to the io_uring Asynchronous I/O Framework* (E/S com polling). https://blogs.oracle.com/linux/post/an-introduction-to-the-io-uring-asynchronous-io-framework
- Microsoft Learn. *File Caching* (lazy writer, write-through). https://learn.microsoft.com/en-us/windows/win32/fileio/file-caching
- Microsoft Learn. *DeleteFileW function*. https://learn.microsoft.com/windows/win32/api/fileapi/nf-fileapi-deletefilew
- Apple. *fsync(2) man page* (F_FULLFSYNC). https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/fsync.2.html
- Apple. *Apple Platform Security — Role of Apple File System*. https://support.apple.com/en-me/guide/security/seca6147599e/web

## 8. Declaração de autoria e uso de IA

Usamos IA para corretude de alguns códigos e definições de hipóteses.