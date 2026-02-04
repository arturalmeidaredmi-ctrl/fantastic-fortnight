import sqlite3

# Conecta ao banco de dados existente
conn = sqlite3.connect('database.db')
cursor = conn.cursor()

print("🥗 Criando a tabela 'dietas'...")

# Cria a tabela com a estrutura correta (ID, usuario, texto e data)
cursor.execute('''
    CREATE TABLE IF NOT EXISTS dietas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id INTEGER,
        conteudo_dieta TEXT,
        data_criacao DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (usuario_id) REFERENCES usuarios (id)
    )
''')

conn.commit()
conn.close()

print("✅ Tabela criada com sucesso! O erro vai sumir.")