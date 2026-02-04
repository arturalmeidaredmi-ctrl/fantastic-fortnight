import sqlite3
import json
import requests
from functools import wraps
from flask import Flask, render_template, request, redirect, session, jsonify, make_response, send_file
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
import google.generativeai as genai
from xhtml2pdf import pisa
from io import BytesIO
import markdown

app = Flask(__name__)
app.secret_key = 'chave_mestra_fitpulse_elite'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

# --- CONFIGURAÇÃO DA IA (AUTO-DETECTAR MODELO) ---
import google.generativeai as genai

CHAVE_GEMINI = "AIzaSyAtRM4wvqdnenS5YGzmlE37HO_3HfGG6u0" # Sua chave
genai.configure(api_key=CHAVE_GEMINI)

# Variável para guardar o modelo que funcionar
modelo_escolhido = None

try:
    print("🔍 Procurando modelos disponíveis na sua conta...")
    # Pede para a API listar o que você tem acesso
    for m in genai.list_models():
        # Procura um modelo que gera texto (generateContent) e tem 'gemini' no nome
        if 'generateContent' in m.supported_generation_methods:
            if 'gemini' in m.name:
                modelo_escolhido = genai.GenerativeModel(m.name)
                print(f"✅ MODELO ENCONTRADO E SELECIONADO: {m.name}")
                break
    
    if not modelo_escolhido:
        # Se não achar nada na lista, tenta o 'gemini-1.0-pro' como última esperança
        print("⚠️ Nenhum modelo listado. Tentando forçar gemini-1.0-pro...")
        modelo_escolhido = genai.GenerativeModel('gemini-1.0-pro')

except Exception as e:
    print(f"❌ Erro ao listar modelos: {e}")
    # Fallback de segurança
    modelo_escolhido = genai.GenerativeModel('gemini-pro')

# Compatibilidade com o código existente
model = modelo_escolhido
modelo_texto = modelo_escolhido
modelo_visao = modelo_escolhido

# --- BANCO DE DADOS ---
def get_db_connection():
    conn = sqlite3.connect('database.db')
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    # Tabela com controle de assinatura
    conn.execute('''
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            senha TEXT NOT NULL,
            status_assinatura TEXT DEFAULT 'inativo',
            data_fim_assinatura TEXT
        )
    ''')
    # Tabelas auxiliares
    conn.execute('''CREATE TABLE IF NOT EXISTS perfil (id INTEGER PRIMARY KEY AUTOINCREMENT, usuario_id INTEGER NOT NULL UNIQUE, idade INTEGER, peso REAL, altura REAL, genero TEXT, objetivo TEXT, nivel_atividade TEXT, analise_ia TEXT, FOREIGN KEY (usuario_id) REFERENCES usuarios (id))''')
    conn.execute('''CREATE TABLE IF NOT EXISTS treinos (id INTEGER PRIMARY KEY AUTOINCREMENT, usuario_id INTEGER NOT NULL, exercicio TEXT NOT NULL, grupo TEXT NOT NULL, intensidade TEXT NOT NULL, data_treino TEXT NOT NULL, status TEXT DEFAULT 'Pendente', FOREIGN KEY (usuario_id) REFERENCES usuarios (id))''')
    # --- ADICIONE ESTA PARTE NOVA ---
    conn.execute('''
        CREATE TABLE IF NOT EXISTS cronograma_ativo (
            usuario_id INTEGER PRIMARY KEY,
            conteudo TEXT,
            data_atualizacao DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (usuario_id) REFERENCES usuarios (id)
        )
    ''')
    # --------------------------------
    conn.commit(); conn.close()

init_db()

# --- SEGURANÇA (VERIFICA SE PAGOU) ---
def assinatura_requerida(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session: return redirect('/login')
        
        conn = get_db_connection()
        usuario = conn.execute('SELECT status_assinatura, data_fim_assinatura FROM usuarios WHERE id = ?', (session['user_id'],)).fetchone()
        conn.close()
        
        # Bloqueia se inativo
        if not usuario or usuario['status_assinatura'] != 'ativo':
            return redirect('/planos')
            
        # Bloqueia se venceu
        if usuario['data_fim_assinatura']:
            try:
                data_validade = datetime.strptime(usuario['data_fim_assinatura'], '%Y-%m-%d')
                if datetime.now() > data_validade:
                    conn = get_db_connection()
                    conn.execute("UPDATE usuarios SET status_assinatura = 'inativo' WHERE id = ?", (session['user_id'],))
                    conn.commit(); conn.close()
                    return redirect('/planos')
            except: pass
            
        return f(*args, **kwargs)
    return decorated_function

# --- ROTAS PRINCIPAIS ---
@app.route('/')
def home():
    if session.get('user_id'): return redirect('/dashboard')
    return render_template('landing.html')

@app.route('/planos')
def planos():
    return render_template('planos.html')

@app.route('/registro', methods=['GET', 'POST'])
def registro():
    erro = None
    if request.method == 'POST':
        # (Lógica de registro padrão mantida...)
        nome = request.form.get('nome'); email = request.form.get('email'); senha = request.form.get('senha')
        if nome and email and senha:
            hashed_password = generate_password_hash(senha); conn = get_db_connection()
            try:
                conn.execute('INSERT INTO usuarios (nome, email, senha, status_assinatura) VALUES (?, ?, ?, ?)', (nome, email, hashed_password, 'inativo'))
                conn.commit(); conn.close(); return redirect('/login')
            except sqlite3.IntegrityError: erro = 'Email já existe.'
            finally: conn.close()
        else: erro = 'Preencha tudo.'
    return render_template('registro.html', erro=erro)

@app.route('/login', methods=['GET', 'POST'])
def login():
    erro = None
    if request.method == 'POST':
        email = request.form.get('email'); senha = request.form.get('senha'); conn = get_db_connection()
        usuario = conn.execute('SELECT * FROM usuarios WHERE email = ?', (email,)).fetchone(); conn.close()
        if usuario and check_password_hash(usuario['senha'], senha):
            session['user_id'] = usuario['id']; session['nome'] = usuario['nome']
            # Redireciona baseado no pagamento
            if usuario['status_assinatura'] == 'ativo': return redirect('/dashboard')
            else: return redirect('/planos')
        else: erro = 'Dados incorretos.'
    return render_template('login.html', erro=erro)

@app.route('/logout')
def logout(): session.clear(); return redirect('/')

@app.route('/dashboard')
@assinatura_requerida
def dashboard():
    user_id = session['user_id']
    conn = get_db_connection()
    
    # 1. Busca treinos manuais
    treinos = conn.execute('SELECT * FROM treinos WHERE usuario_id = ? ORDER BY data_treino DESC', (user_id,)).fetchall()
    
    # 2. Estatísticas
    total = len(treinos)
    concluidos = conn.execute("SELECT COUNT(*) FROM treinos WHERE usuario_id = ? AND status = 'Concluído'", (user_id,)).fetchone()[0]
    hardcore = conn.execute("SELECT COUNT(*) FROM treinos WHERE usuario_id = ? AND intensidade = 'Alta 🔥'", (user_id,)).fetchone()[0]
    
    # 3. Gráfico
    dados_grafico = conn.execute("SELECT grupo, COUNT(*) FROM treinos WHERE usuario_id = ? GROUP BY grupo", (user_id,)).fetchall()
    labels = [row[0] for row in dados_grafico]
    valores = [row[1] for row in dados_grafico]
    
    # 4. Perfil (Com conversão de texto)
    perfil_db = conn.execute('SELECT * FROM perfil WHERE usuario_id = ?', (user_id,)).fetchone()
    
    # Truque para poder editar o perfil (já que sqlite3.Row é bloqueado para edição)
    perfil = dict(perfil_db) if perfil_db else None

    if perfil and perfil.get('analise_ia'):
        import markdown
        try:
            # Transforma os asteriscos ** em negrito <b>
            perfil['analise_ia'] = markdown.markdown(perfil['analise_ia'])
        except:
            perfil['analise_ia'] = perfil['analise_ia'].replace('\n', '<br>')

    # 5. --- CORREÇÃO AQUI ---
    # Buscamos o último cronograma ordenando pelo ID (que é numérico e sempre existe)
    # Isso evita o erro de procurar a coluna "data_atualizacao" ou "data_criacao"
    ultimo_cronograma = conn.execute('SELECT conteudo FROM cronograma_ativo WHERE usuario_id = ? ORDER BY id DESC LIMIT 1', (user_id,)).fetchone()
    
    cronograma_html = None
    if ultimo_cronograma:
        try:
            import markdown
            cronograma_html = markdown.markdown(ultimo_cronograma['conteudo'])
        except:
            cronograma_html = ultimo_cronograma['conteudo'].replace('\n', '<br>')

    # --- NOVO: BUSCA A ÚLTIMA DIETA ---
    ultima_dieta = conn.execute('SELECT conteudo_dieta FROM dietas WHERE usuario_id = ? ORDER BY id DESC LIMIT 1', (user_id,)).fetchone()
    
    dieta_html = None
    if ultima_dieta:
        dieta_html = ultima_dieta['conteudo_dieta'].replace('\n', '<br>')
    # ----------------------------------

    conn.close()

    return render_template('dashboard.html', 
                           dieta_atual=dieta_html,  # <--- Mande essa nova variável
                           cronograma_ativo=cronograma_html,
                           lista=treinos, total=total, concluidos=concluidos, hardcore=hardcore, labels=labels, valores=valores, usuario_atual=session['nome'], perfil=perfil)

# --- ROTA NOVA: RASTREAR O CLIQUE ---
@app.route('/iniciar_checkout')
def iniciar_checkout():
    if 'user_id' not in session:
        return redirect('/login')
    
    # 1. LOG DE RASTREAMENTO
    print(f"\n🚀 CHECKOUT INICIADO: O usuário {session.get('nome')} clicou em ASSINAR.")
    print(f"   Redirecionando para Perfect Pay...")
    
    # 2. SEU LINK DE CHECKOUT (Coloque o link da Perfect Pay aqui)
    LINK_PERFECT_PAY = "https://go.perfectpay.com.br/PPU38CQ685M" 
    
    # Se quiser passar o email automaticamente para o checkout (opcional, ajuda a converter):
    # Retire o comentário abaixo se quiser testar:
    # email_usuario = session.get('email_usuario_se_tiver_guardado') 
    # return redirect(f"{LINK_PERFECT_PAY}?email={email_usuario}")

    return redirect(LINK_PERFECT_PAY)

@app.route('/webhook_perfectpay', methods=['POST'])
def webhook_perfectpay():
    print("\n🔔 --- NOVO AVISO DE PAGAMENTO RECEBIDO ---")
    
    # 1. PEGAR DADOS (PRIORIDADE PARA JSON)
    dados = request.get_json(silent=True)
    if not dados:
        dados = request.form
    
    print(f"📦 DADOS RECEBIDOS: {dados}")

    # 2. TOKEN CORRETO (PEGUEI DO SEU LOG)
    SEU_TOKEN_CONFIGURADO = "58d118ae245a3677673bc2fe17f3e012" # <--- O TOKEN CURTO
    
    # Tenta pegar o token do JSON ou do Form
    token_recebido = dados.get('token')
    
    print(f"🔑 Token Recebido: '{token_recebido}'")

    if token_recebido != SEU_TOKEN_CONFIGURADO:
        print("❌ ERRO: Token Inválido!")
        return jsonify({'erro': 'Token invalido'}), 403

    # 3. EXTRAIR DADOS DO CLIENTE (LÓGICA HÍBRIDA)
    # Tenta pegar direto (Form) ou dentro do dicionário customer (JSON)
    try:
        if 'customer' in dados and isinstance(dados['customer'], dict):
            # Formato JSON Novo
            email_cliente = dados['customer'].get('email')
            nome_cliente = dados['customer'].get('full_name')
        else:
            # Formato Antigo
            email_cliente = dados.get('customer_email')
            nome_cliente = "Cliente"

        status = str(dados.get('sale_status_enum'))
        
    except Exception as e:
        print(f"❌ ERRO AO LER DADOS: {e}")
        return jsonify({'erro': 'Erro leitura'}), 400

    print(f"🔎 Processando: {email_cliente} | Status: {status}")

    # 4. ATUALIZAR BANCO
    conn = get_db_connection()
    usuario = conn.execute("SELECT * FROM usuarios WHERE email = ?", (email_cliente,)).fetchone()

    if usuario:
        # Status 2 = Aprovado | Status 1 = Pendente (Boleto/Pix Gerado)
        if status == '2':
            data_final = (datetime.now() + timedelta(days=30)).strftime('%Y-%m-%d')
            conn.execute("UPDATE usuarios SET status_assinatura = 'ativo', data_fim_assinatura = ? WHERE email = ?", (data_final, email_cliente))
            conn.commit()
            print(f"🏆 SUCESSO: ACESSO LIBERADO PARA {email_cliente}!")
        
        elif status == '1':
            print(f"⏳ PAGAMENTO PENDENTE: O usuário gerou um Boleto ou PIX, mas ainda não pagou.")
            print(f"   Aguardando o status mudar para 2 (Aprovado).")
        
        else:
            print(f"⚠️ Status da venda: {status} (Ainda não liberado)")
    else:
        print(f"❌ ERRO: O email '{email_cliente}' pagou mas não tem conta no site.")
        print("   DICA: Crie uma conta no site com ESSE MESMO email para testar.")

    conn.close()
    return jsonify({'status': 'recebido'})

# --- ROTAS DE SIMULAÇÃO E FUNCIONALIDADES ---
@app.route('/simular_pagamento')
def simular_pagamento():
    if not session.get('user_id'): return redirect('/login')
    data_final = (datetime.now() + timedelta(days=30)).strftime('%Y-%m-%d')
    conn = get_db_connection()
    conn.execute("UPDATE usuarios SET status_assinatura = 'ativo', data_fim_assinatura = ? WHERE id = ?", (data_final, session['user_id']))
    conn.commit(); conn.close()
    return redirect('/dashboard')

# (Demais rotas: salvar_perfil, consultar_ia, analisar_comida_ia, baixar_pdf, adicionar, concluir, excluir... Mantenha as que você já tem no código anterior, elas não precisam de login da Perfect Pay)

# ... (Copie o final do código anterior aqui para as rotas CRUD e IA) ...
# Para facilitar, vou incluir as essenciais de volta:

@app.route('/salvar_perfil', methods=['POST'])
def salvar_perfil():
    if not session.get('user_id'): return redirect('/login')
    # (Lógica de perfil e IA mantida...)
    analise_ia = "Análise indisponível."
    if modelo_texto:
        try:
            prompt = f"Analise atleta: {request.form.get('idade')} anos, {request.form.get('peso')}kg, {request.form.get('objetivo')}. Dê dicas."
            analise_ia = modelo_texto.generate_content(prompt).text
        except: pass
    conn = get_db_connection(); user_id = session['user_id']
    existe = conn.execute('SELECT 1 FROM perfil WHERE usuario_id = ?', (user_id,)).fetchone()
    if existe:
        conn.execute('UPDATE perfil SET idade=?, peso=?, altura=?, genero=?, objetivo=?, nivel_atividade=?, analise_ia=? WHERE usuario_id=?', (request.form.get('idade'), request.form.get('peso'), request.form.get('altura'), request.form.get('genero'), request.form.get('objetivo'), request.form.get('nivel'), analise_ia, user_id))
    else:
        conn.execute('INSERT INTO perfil (usuario_id, idade, peso, altura, genero, objetivo, nivel_atividade, analise_ia) VALUES (?, ?, ?, ?, ?, ?, ?, ?)', (user_id, request.form.get('idade'), request.form.get('peso'), request.form.get('altura'), request.form.get('genero'), request.form.get('objetivo'), request.form.get('nivel'), analise_ia))
    conn.commit(); conn.close(); return redirect('/dashboard')

@app.route('/api/chat', methods=['POST'])
def chat_ia():
    if 'user_id' not in session: return jsonify({'resposta': "Faça login."})

    dados = request.get_json()
    mensagem = dados.get('msg')
    
    if not mensagem: return jsonify({'resposta': "..."})

    try:
        # Gera na IA
        prompt = "Aja como o FitPulse. Responda curto: " + mensagem
        response = modelo_escolhido.generate_content(prompt)
        texto_ia = response.text
        
        # SALVA COMO NOVO REGISTRO (INSERT simples)
        conn = get_db_connection()
        conn.execute("INSERT INTO cronograma_ativo (usuario_id, conteudo) VALUES (?, ?)", (session['user_id'], texto_ia))
        conn.commit()
        conn.close()

        # Retorna formatado
        try: import markdown; html = markdown.markdown(texto_ia)
        except: html = texto_ia.replace('\n', '<br>')
        return jsonify({'resposta': html})

    except sqlite3.IntegrityError:
        # Já existe um registro com essa PK
        return jsonify({'resposta': 'Já existe um cronograma salvo. Apague ou atualize antes de salvar novo.'})
    except Exception as e:
        print(f"Erro: {e}")
        return jsonify({'resposta': "Erro na IA."})

@app.route('/analisar_comida_ia', methods=['POST'])
def analisar_comida_ia():
    if not session.get('user_id') or 'imagem' not in request.files: 
        return jsonify({'resposta': 'Erro: Login ou Imagem faltando.'})
    
    try:
        # 1. IA Analisa
        img = request.files['imagem']
        prompt = "Analise as calorias e macros (Proteína, Carb, Gordura) deste prato. Seja direto e resumido."
        
        resp = modelo_visao.generate_content([prompt, {"mime_type": img.content_type, "data": img.read()}]).text
        
        # 2. Formata Markdown -> HTML (O Pulo do Gato visual)
        import markdown
        try:
            texto_formatado = markdown.markdown(resp)
        except:
            texto_formatado = resp.replace('\n', '<br>')

        # 3. SALVAR NO BANCO (Salva o HTML pronto para exibir fácil depois)
        conn = get_db_connection()
        conn.execute("INSERT INTO dietas (usuario_id, conteudo_dieta) VALUES (?, ?)", (session['user_id'], texto_formatado))
        conn.commit()
        conn.close()

        # 4. Retorna para o Modal
        return jsonify({'resposta': texto_formatado})

    except Exception as e:
        print(f"Erro Nutri: {e}")
        return jsonify({'resposta': 'Erro ao analisar imagem.'})

@app.route('/adicionar', methods=['POST'])
def adicionar():
    if not session.get('user_id'): return redirect('/login')
    conn = get_db_connection()
    conn.execute('INSERT INTO treinos (usuario_id, exercicio, grupo, intensidade, data_treino) VALUES (?, ?, ?, ?, ?)', (session['user_id'], request.form.get('exercicio'), request.form.get('grupo'), request.form.get('intensidade'), request.form.get('data') or datetime.today().strftime('%Y-%m-%d')))
    conn.commit(); conn.close(); return redirect('/dashboard')

@app.route('/concluir/<int:id>')
def concluir(id): conn = get_db_connection(); conn.execute("UPDATE treinos SET status = 'Concluído' WHERE id = ?", (id,)); conn.commit(); conn.close(); return redirect('/dashboard')
@app.route('/excluir/<int:id>')
def excluir(id): conn = get_db_connection(); conn.execute('DELETE FROM treinos WHERE id = ?', (id,)); conn.commit(); conn.close(); return redirect('/dashboard')
@app.route('/baixar_pdf')
def baixar_pdf():
    # 1. Segurança
    if 'user_id' not in session:
        return redirect('/login')

    user_id = session['user_id']
    conn = get_db_connection()

    # 2. Busca Treinos Manuais (Traz até 30)
    treinos = conn.execute('SELECT * FROM treinos WHERE usuario_id = ? ORDER BY data_treino DESC LIMIT 30', (user_id,)).fetchall()
    
    # 3. BUSCA O HISTÓRICO DA IA
    # Importante: Trazemos tudo ordenado do mais novo para o mais antigo
    historico_ia_db = conn.execute('SELECT conteudo, data_criacao FROM cronograma_ativo WHERE usuario_id = ? ORDER BY id DESC', (user_id,)).fetchall()
    
    conn.close()

    # 4. Formata a Lista de Cronogramas
    import markdown
    lista_cronogramas = []
    
    for item in historico_ia_db:
        # --- AQUI ESTAVA O ERRO ---
        # Não use item.get('conteudo'). Use item['conteudo']
        conteudo_bruto = item['conteudo'] 
        data_criacao = item['data_criacao']
        # --------------------------

        try:
            texto_html = markdown.markdown(conteudo_bruto)
        except:
            texto_html = conteudo_bruto.replace('\n', '<br>')
            
        lista_cronogramas.append({
            'data': data_criacao,
            'texto': texto_html
        })

    # 5. Renderiza o HTML e cria o PDF
    # Se a lista estiver vazia, o template vai saber lidar
    html_pronto = render_template('pdf_treino.html',
        nome_aluno=session['nome'],
        data_geracao=datetime.now().strftime('%d/%m/%Y'),
        treinos=treinos,
        lista_cronogramas=lista_cronogramas 
    )

    pdf_buffer = BytesIO()
    pisa_status = pisa.CreatePDF(BytesIO(html_pronto.encode('utf-8')), dest=pdf_buffer)

    if pisa_status.err:
        return "Erro ao gerar PDF"

    pdf_buffer.seek(0)
    return send_file(pdf_buffer, as_attachment=True, download_name=f'Relatorio_FitPulse_{session["nome"]}.pdf')

if __name__ == '__main__':
    app.run(debug=True)