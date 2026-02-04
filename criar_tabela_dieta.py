import sqlite3

conn = sqlite3.connect('database.db')
cursor = conn.cursor()

print("🥗 Criando tabela de Histórico Nutricional...")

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
print("✅ Tabela 'dietas' pronta!")