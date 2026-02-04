import sqlite3

# Conecta no banco
conn = sqlite3.connect('database.db')
cursor = conn.cursor()

print("🚨 INICIANDO REPARO DO BANCO DE DADOS...")

# 1. Apaga a tabela antiga que está dando erro
cursor.execute("DROP TABLE IF EXISTS cronograma_ativo")

# 2. Cria a tabela NOVA com a coluna 'data_criacao' OBRIGATÓRIA
cursor.execute('''
    CREATE TABLE cronograma_ativo (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id INTEGER,
        conteudo TEXT,
        data_criacao DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (usuario_id) REFERENCES usuarios (id)
    )
''')

conn.commit()
conn.close()

print("✅ SUCESSO! A tabela foi recriada com a coluna 'data_criacao'.")