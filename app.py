import streamlit as st
import sqlite3
import pandas as pd
from datetime import datetime
import urllib.parse
import os

# --- CONFIGURAÇÃO DA PÁGINA ---
st.set_page_config(page_title="Sistema Barbearia", page_icon="💈", layout="centered")

# --- CONEXÃO COM BANCO DE DADOS ---
# Para rodar localmente agora, usamos SQLite. 
# Para nuvem (Supabase/Render), você usará st.connection ou psycopg2 aqui.
def get_db_connection():
    diretorio_script = os.path.dirname(os.path.abspath(__file__))
    caminho_banco = os.path.join(diretorio_script, 'barbearia_web.db')
    conn = sqlite3.connect(caminho_banco, check_same_thread=False)
    return conn

def inicializar_banco():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS funcionarios (id INTEGER PRIMARY KEY, nome TEXT, pin TEXT UNIQUE, is_dono BOOLEAN)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS servicos (id INTEGER PRIMARY KEY, nome TEXT, preco_base REAL)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS registros (id INTEGER PRIMARY KEY, id_funcionario INTEGER, nome_servico TEXT, valor_pago REAL, data_hora TEXT)''')
    
    # Popular dados se estiver vazio
    cursor.execute("SELECT COUNT(*) FROM funcionarios")
    if cursor.fetchone()[0] == 0:
        cursor.executemany("INSERT INTO funcionarios (nome, pin, is_dono) VALUES (?, ?, ?)", 
                           [("Chefe", "0000", True), ("João", "1234", False), ("Carlos", "5678", False)])
        cursor.executemany("INSERT INTO servicos (nome, preco_base) VALUES (?, ?)", 
                           [("Corte Americano", 35.0), ("Degradê", 30.0), ("Barba", 20.0), ("Combo", 50.0)])
    conn.commit()
    conn.close()

# --- GERENCIAMENTO DE ESTADO (SESSÃO) ---
if 'usuario_logado' not in st.session_state:
    st.session_state.usuario_logado = None

# Inicializa o DB ao abrir o app
inicializar_banco()

# ==========================================
# TELA 1: LOGIN
# ==========================================
def tela_login():
    st.markdown("<h1 style='text-align: center;'>💈 Barbearia</h1>", unsafe_allow_html=True)
    st.markdown("<h3 style='text-align: center;'>Bater Ponto / Entrar</h3>", unsafe_allow_html=True)
    
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        pin_digitado = st.text_input("Digite seu PIN", type="password", key="pin_input")
        if st.button("Entrar", use_container_width=True, type="primary"):
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT id, nome, is_dono FROM funcionarios WHERE pin = ?", (pin_digitado,))
            usuario = cursor.fetchone()
            conn.close()
            
            if usuario:
                st.session_state.usuario_logado = {"id": usuario[0], "nome": usuario[1], "is_dono": usuario[2]}
                st.rerun() # Recarrega a página para mudar de tela
            else:
                st.error("PIN incorreto ou não cadastrado.")

# ==========================================
# TELA 2: FUNCIONÁRIO
# ==========================================
def tela_funcionario():
    usuario = st.session_state.usuario_logado
    
    col_header1, col_header2 = st.columns([3, 1])
    with col_header1:
        st.title(f"Olá, {usuario['nome']}! ✂️")
    with col_header2:
        if st.button("Encerrar Turno"):
            st.session_state.usuario_logado = None
            st.rerun()

    conn = get_db_connection()
    
    # Formulário de Novo Atendimento
    st.subheader("Novo Atendimento")
    servicos_df = pd.read_sql_query("SELECT nome, preco_base FROM servicos", conn)
    
    with st.form("form_registro", clear_on_submit=True):
        servico_selecionado = st.selectbox("Serviço Realizado", servicos_df['nome'].tolist())
        
        # Pega o preço base do serviço selecionado
        preco_sugerido = float(servicos_df[servicos_df['nome'] == servico_selecionado]['preco_base'].iloc[0])
        valor_cobrado = st.number_input("Valor Cobrado (R$)", value=preco_sugerido, step=1.0, format="%.2f")
        
        submit = st.form_submit_button("Confirmar Registro", type="primary")
        
        if submit:
            agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cursor = conn.cursor()
            cursor.execute("INSERT INTO registros (id_funcionario, nome_servico, valor_pago, data_hora) VALUES (?, ?, ?, ?)",
                           (usuario['id'], servico_selecionado, valor_cobrado, agora))
            conn.commit()
            st.success(f"✅ Registrado: {servico_selecionado} por R$ {valor_cobrado:.2f}")

    # Histórico do Dia do Funcionário
    st.divider()
    st.subheader("Seus Atendimentos Hoje")
    hoje = datetime.now().strftime("%Y-%m-%d")
    
    historico_df = pd.read_sql_query(f"""
        SELECT time(data_hora) as Hora, nome_servico as Serviço, valor_pago as Valor 
        FROM registros 
        WHERE id_funcionario = {usuario['id']} AND date(data_hora) = '{hoje}'
        ORDER BY data_hora DESC
    """, conn)
    
    if historico_df.empty:
        st.info("Nenhum atendimento registrado hoje.")
    else:
        st.dataframe(historico_df, use_container_width=True, hide_index=True)
        
    conn.close()

# ==========================================
# TELA 3: DONO (DASHBOARD)
# ==========================================
def tela_dono():
    col_header1, col_header2 = st.columns([3, 1])
    with col_header1:
        st.title("👑 Painel do Proprietário")
    with col_header2:
        if st.button("Sair"):
            st.session_state.usuario_logado = None
            st.rerun()

    conn = get_db_connection()
    hoje = datetime.now().strftime("%Y-%m-%d")
    data_formatada = datetime.now().strftime('%d/%m/%Y')

    # Totais
    totais = pd.read_sql_query(f"SELECT SUM(valor_pago) as total_dia, COUNT(*) as qtd_cortes FROM registros WHERE date(data_hora) = '{hoje}'", conn)
    total_dia = totais['total_dia'].iloc[0] or 0.0
    qtd_cortes = totais['qtd_cortes'].iloc[0] or 0

    col1, col2 = st.columns(2)
    col1.metric("Faturamento Hoje", f"R$ {total_dia:.2f}")
    col2.metric("Atendimentos Hoje", f"{qtd_cortes}")

    st.divider()

    # Desempenho por Barbeiro
    st.subheader("Desempenho por Barbeiro")
    desempenho_df = pd.read_sql_query(f"""
        SELECT f.nome as Barbeiro, COUNT(r.id) as Cortes, SUM(r.valor_pago) as Faturamento
        FROM registros r
        JOIN funcionarios f ON r.id_funcionario = f.id
        WHERE date(r.data_hora) = '{hoje}'
        GROUP BY f.id
    """, conn)
    
    if desempenho_df.empty:
        st.info("Nenhum registro encontrado hoje.")
    else:
        st.dataframe(desempenho_df, use_container_width=True, hide_index=True)

    st.divider()
    
    # Geração do Link do WhatsApp
    st.subheader("Fechamento")
    
    texto_relatorio = f"💈 *FECHAMENTO BARBEARIA* 💈\n📅 Data: {data_formatada}\n\n"
    for index, row in desempenho_df.iterrows():
        texto_relatorio += f"✂️ *{row['Barbeiro']}*: {row['Cortes']} atend. | R$ {row['Faturamento']:.2f}\n"
    texto_relatorio += f"\n💰 *Faturamento Bruto:* R$ {total_dia:.2f}"
    
    texto_url = urllib.parse.quote(texto_relatorio)
    numero_dono = "5587991919496"
    link_zap = f"https://wa.me/{numero_dono}?text={texto_url}"

    # Botão visual do Streamlit que age como link HTML
    st.markdown(f'''
        <a href="{link_zap}" target="_blank">
            <button style="background-color:#25D366; color:white; border:none; padding:10px 20px; border-radius:5px; font-weight:bold; font-size:16px; width:100%; cursor:pointer;">
                🟢 Enviar Resumo para o WhatsApp
            </button>
        </a>
    ''', unsafe_allow_html=True)
    
    conn.close()

# --- ROTEADOR DE TELAS ---
if st.session_state.usuario_logado is None:
    tela_login()
elif st.session_state.usuario_logado['is_dono']:
    tela_dono()
else:
    tela_funcionario()