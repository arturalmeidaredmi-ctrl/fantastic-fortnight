import sqlite3

# Conecta ao banco de dados
conn = sqlite3.connect('database.db')
cursor = conn.cursor()

print("🔧 Corrigindo a tabela cronograma_ativo...")

# 1. Apaga a tabela antiga (que está sem a coluna de data)
cursor.execute("DROP TABLE IF EXISTS cronograma_ativo")

# 2. Cria a tabela nova COMPLETA (com id, usuario_id, conteudo e DATA)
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

print("✅ BANCO CORRIGIDO! A coluna 'data_criacao' foi criada.")
print("Pode rodar o 'python app.py' novamente.")