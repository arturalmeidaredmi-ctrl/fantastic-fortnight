import sqlite3

# Conecta ao banco
conn = sqlite3.connect('database.db')
cursor = conn.cursor()

print("🔧 Corrigindo tabela 'cronograma_ativo'...")

# 1. Apaga a tabela antiga (que tem a coluna errada)
cursor.execute("DROP TABLE IF EXISTS cronograma_ativo")

# 2. Cria a tabela nova (com a coluna usuario_id CORRETA)
cursor.execute('''
    CREATE TABLE cronograma_ativo (
        usuario_id INTEGER PRIMARY KEY,
        conteudo TEXT,
        data_atualizacao DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (usuario_id) REFERENCES usuarios (id)
    )
''')

conn.commit()
conn.close()

print("✅ FEITO! Tabela recriada com a coluna 'usuario_id'.")
print("Pode rodar o 'python app.py' agora.")