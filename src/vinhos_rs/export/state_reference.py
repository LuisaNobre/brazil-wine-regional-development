"""Definição única das capitais excluídas na comparação alternativa."""
CAPITALS = {
    "RS": {"codigo_ibge": "4314902", "nome": "Porto Alegre"},
    "SC": {"codigo_ibge": "4205407", "nome": "Florianópolis"},
    "SP": {"codigo_ibge": "3550308", "nome": "São Paulo"},
    "ES": {"codigo_ibge": "3205309", "nome": "Vitória"},
}


def reference(exclude_capital):
    return {"id": "sem_capital" if exclude_capital else "completo",
            "nome": "Estado sem a capital" if exclude_capital else "Estado completo",
            "capitais": CAPITALS}
