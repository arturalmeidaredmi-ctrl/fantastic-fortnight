import sqlite3

conn = sqlite3.connect('database.db')
cursor = conn.cursor()

print("🔧 Atualizando banco para suportar Histórico de IA...")

# 1. Apaga a tabela antiga (que só aceitava 1 treino)
cursor.execute("DROP TABLE IF EXISTS cronograma_ativo")

# 2. Cria a nova tabela (Com ID próprio, permitindo múltiplos registros)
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
print("✅ SUCESSO! Agora todos os treinos serão salvos, não apenas o último.")