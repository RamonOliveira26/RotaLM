"""Banco original RotaLM v1, em português, com gabaritos revisáveis."""

from rotalm.model.tokenize import EXAMPLES

WRITING = (
    (EXAMPLES["email-pt"], ("quinta", "14h", "mesma sala", "confirm")),
    (
        "Convide os voluntários para a coleta de livros no sábado às 9h na praça. Peça uma sacola.",
        ("sábado", "9h", "praça", "sacola"),
    ),
    (
        "Envie um lembrete para devolver a chave azul à recepção até sexta. Peça recibo.",
        ("chave azul", "recepção", "sexta", "recibo"),
    ),
    (
        "Agradeça a doação de cadernos da turma B em uma nota e cite a biblioteca.",
        ("agrade", "cadernos", "turma b", "biblioteca"),
    ),
    (
        "Escreva um aviso para o elevador em manutenção até 16h. Indique a rampa do bloco A.",
        ("elevador", "16h", "rampa", "bloco a"),
    ),
    (
        "Solicite ao depósito um orçamento de 12 caixas de papel. Mencione o frete para Santos.",
        ("orçamento", "12", "frete", "santos"),
    ),
    (
        "Recuse com cortesia a proposta de palestra em julho e ofereça agosto. Agradeça.",
        ("palestra", "julho", "agosto", "agrade"),
    ),
    (
        "Peça desculpas pelo atraso do ônibus 47. Informe a nova partida às 18h no portão 3.",
        ("desculp", "47", "18h", "portão 3"),
    ),
    (
        "Redija uma instrução para cadastrar a bicicleta pelo portal. Cite foto e número de série.",
        ("bicicleta", "portal", "foto", "série"),
    ),
    (
        "Anuncie a abertura das inscrições do coral no dia 8. Indique o formulário e a taxa de 5 reais.",
        ("coral", "8", "formulário", "5 reais"),
    ),
)

SUMMARY = (
    (
        "A horta pediu 30 mudas. Só 18 chegaram por causa da chuva. O restante virá em maio.",
        ("18", "chuva", "maio"),
    ),
    (
        "A biblioteca ganhou um scanner. As cópias em papel continuam pagas. A digitalização é gratuita.",
        ("scanner", "pagas", "gratuita"),
    ),
    (
        "Uma vistoria encontrou rachaduras na ponte. Até a reforma, só pedestres podem atravessar.",
        ("rachaduras", "ponte", "pedestres"),
    ),
    (
        "O grupo testou lona e algodão. A lona resistiu à água. O algodão secou antes.",
        ("lona", "água", "algodão"),
    ),
    (
        "Na votação, 14 escolheram teatro e 9 escolheram cinema. O espetáculo será domingo.",
        ("14", "teatro", "domingo"),
    ),
    (
        "O trem parou em Limoeiro por falta de energia. Um ônibus levou os passageiros até Areias.",
        ("energia", "ônibus", "areias"),
    ),
    (
        "O laboratório mediu o dobro de ruído no pátio em relação à sala. A janela estava fechada.",
        ("dobro", "pátio", "fechada"),
    ),
    (
        "O livro azul saiu de catálogo em março. A edição digital permanece à venda.",
        ("março", "digital", "venda"),
    ),
    (
        "As flores abertas atraíram abelhas pela manhã. À tarde só apareceram borboletas.",
        ("abelhas", "manhã", "borboletas"),
    ),
    (
        "A feira trocou copos de plástico por canecas. A organização registrou menos lixo na segunda edição.",
        ("canecas", "menos lixo", "segunda"),
    ),
)

MATH = (
    (
        "Uma barra de 15 metros é cortada em 6 partes iguais. Qual o comprimento de uma parte e de três partes, em metros?",
        (2.5, 7.5),
    ),
    (
        "Um casaco de 80 reais tem desconto de 15%. Quanto se desconta e quanto se paga?",
        (12.0, 68.0),
    ),
    ("Um retângulo mede 7 por 4. Informe perímetro e área.", (22.0, 28.0)),
    ("Resolva 3x + 4 = 31. Informe x e o dobro de x.", (9.0, 18.0)),
    ("Quais são a média e a amplitude de 2, 8 e 11?", (7.0, 9.0)),
    (
        "Uma viagem de 180 km dura 3 horas em velocidade constante. Informe km/h e distância em 2 horas.",
        (60.0, 120.0),
    ),
    (
        "Uma caixa tem 5 bolas verdes e 3 azuis. Dê as probabilidades decimais de verde e de azul num sorteio.",
        (0.625, 0.375),
    ),
    (
        "Quantos pacotes completos de 7 figurinhas saem de 52 e quantas sobram?",
        (7.0, 3.0),
    ),
    (
        "Uma sequência aritmética começa em 4 e aumenta de 6 em 6. Informe o quinto e o oitavo termos.",
        (28.0, 46.0),
    ),
    (
        "Um tanque com 45 litros perde 2,5 litros por minuto. Informe o volume após 4 minutos e o tempo total até esvaziar.",
        (35.0, 18.0),
    ),
)

PYTHON = (
    ("a=[8,2,5]\nprint(a[-1], a[0])", (5.0, 8.0)),
    ("s=sum(range(2,9,2))\nprint(s, s//3)", (20.0, 6.0)),
    ("a=[1,2]\nb=a\nb.append(7)\nprint(len(a), sum(b))", (3.0, 10.0)),
    ("d={'a':4}\nprint(d.get('b',9), d['a']+1)", (9.0, 5.0)),
    ("x=3\ny=8\nx,y=y,x+y\nprint(x,y)", (8.0, 11.0)),
    ("s='banana'\nprint(s.count('a'),s.find('na'))", (3.0, 2.0)),
    ("a=[i*i for i in range(5) if i%2]\nprint(len(a),max(a))", (2.0, 9.0)),
    ("x=17\nprint(x//5,x%5)", (3.0, 2.0)),
    ("a=[4,4,7,8]\nprint(len(set(a)),a.index(7))", (3.0, 2.0)),
    ("def f(x,y=2):\n    return x**y\nprint(f(3),f(2,3))", (9.0, 8.0)),
)

STRUCTURED = (
    ("Ficha de Ana com vinte anos. Use nome e idade.", {"nome": "Ana", "idade": 20}),
    (
        "Placa sol, três peças. Use lote em maiúsculas e quantidade.",
        {"lote": "SOL", "quantidade": 3},
    ),
    (
        "O livro Mar está disponível. Use titulo e disponivel booleano.",
        {"titulo": "Mar", "disponivel": True},
    ),
    (
        "Ordene os valores 7, 2 e 5. Use lista crescente e soma.",
        {"lista": [2, 5, 7], "soma": 14},
    ),
    (
        "Converta 125 minutos. Use horas inteiras e minutos restantes.",
        {"horas": 2, "minutos": 5},
    ),
    (
        "Separe o contato bia@exemplo.org. Use usuario e dominio.",
        {"usuario": "bia", "dominio": "exemplo.org"},
    ),
    (
        "Converta 9 de maio de 2024 para ISO 8601 (dia). Use data e ano numérico.",
        {"data": "2024-05-09", "ano": 2024},
    ),
    (
        "Agrupe por paridade os números 3, 4, 1 e 6 mantendo a ordem. Use pares e impares.",
        {"pares": [4, 6], "impares": [3, 1]},
    ),
    (
        "A sala Ipê ainda não tem responsável. Use sala e responsavel nulo.",
        {"sala": "Ipê", "responsavel": None},
    ),
    (
        "Extraia as iniciais maiúsculas de Rui Melo e conte as letras sem espaços. Use iniciais e letras.",
        {"iniciais": "RM", "letras": 7},
    ),
)

MIXED = (
    (EXAMPLES["python-pt"], ("unicos", "[3, 1, 2]")),
    (
        "Calcule o custo de quatro ingressos de 13 reais e peça o pagamento por Pix em uma mensagem.",
        ("52", "pix", "ingressos"),
    ),
    (
        "Resuma o atraso de dois dias na entrega prevista para segunda e anuncie o novo dia.",
        ("quarta", "atraso", "entrega"),
    ),
    (
        "Em português, explique por que len([8,8]) e len({8,8}) diferem. Dê os dois resultados.",
        ("2", "1", "conjunto"),
    ),
    (
        "Convide para uma oficina que começa às 10h e dura 90 minutos. Informe também o fim em formato HHhMM.",
        ("oficina", "10h", "11h30"),
    ),
    (
        "Uma obra exige 15 tábuas e há 9. Solicite por e-mail o número de tábuas que falta e o prazo.",
        ("6", "tábuas", "prazo"),
    ),
    (
        "O time fez 12 pontos antes e 18 agora. Informe o aumento percentual e parabenize a equipe.",
        ("50%", "parabéns", "equipe"),
    ),
    (
        "Traduza red e blue para português e peça ao leitor para escolher uma cor.",
        ("vermelho", "azul", "escolh"),
    ),
    (
        "Dois lotes de 6 e 9 copos chegaram. Informe o total e recomende a reciclagem na mensagem.",
        ("15", "copos", "recicl"),
    ),
    (
        "Leia a previsão de chuva para sábado. Sugira ao visitante levar guarda-chuva e transferir o passeio para o dia seguinte, nomeando o dia.",
        ("chuva", "guarda-chuva", "domingo"),
    ),
)
