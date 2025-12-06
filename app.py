from flask import Flask, render_template, request, redirect, session, url_for, jsonify
import mysql.connector
from decimal import Decimal 

app = Flask(__name__)

app.secret_key = "farmacia_key_segura_2025" 

def conectar():
    
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="",
        database="farmacia",
        port=3406 
    )

def calcular_total_carrinho(itens_carrinho):
    """Calcula o total geral do carrinho com segurança."""
    total_geral = 0.0
    for item in itens_carrinho:
        try:
            
            preco = float(item.get('preco', 0))
            quantidade = int(item.get('quantidade', 0))
            total_geral += preco * quantidade
        except (ValueError, TypeError, Decimal):
            continue
    return total_geral

def get_categorias():
    return ["Remédios", "Higiene", "Beleza", "Vitaminas", "Infantil", "Primeiro-Socorros"]

@app.context_processor
def inject_global_data():
    return dict(categorias=get_categorias())

@app.route("/")
def index():
    db = conectar()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT id, nome, preco, categoria, validade FROM produtos ORDER BY id DESC LIMIT 4")
    produtos_destaque = cursor.fetchall()
    db.close()
    
    for produto in produtos_destaque:
        try:
            produto['preco'] = float(produto['preco']) 
        except (ValueError, TypeError, Decimal):
            produto['preco'] = 0.0

    return render_template("index.html", produtos_destaque=produtos_destaque)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        senha = request.form["senha"]

        db = conectar()
        cursor = db.cursor(dictionary=True)
        
        cursor.execute(
            "SELECT * FROM usuarios WHERE email=%s AND senha=%s",
            (email, senha)
        )
        usuario = cursor.fetchone()
        db.close()

        if usuario:
            session["usuario"] = usuario

            if usuario["tipo"] == "admin":
                return redirect(url_for("admin"))
            else:
                return redirect(url_for("produtos"))
        else:
            return render_template("login.html", erro="Credenciais incorretas.")

    return render_template("login.html")


@app.route("/cadastro", methods=["GET", "POST"])
def cadastro():
    if request.method == "POST":
        nome = request.form["nome"]
        email = request.form["email"]
        senha = request.form["senha"]

        db = conectar()
        cursor = db.cursor()
        cursor.execute(
            "INSERT INTO usuarios (nome, email, senha, tipo) VALUES (%s, %s, %s, %s)",
            (nome, email, senha, "usuario") 
        )
        db.commit()
        db.close()

        return redirect(url_for("login"))

    return render_template("cadastro.html")


@app.route("/produtos")
def produtos():
    if "usuario" not in session:
        return redirect(url_for("login"))

    categoria_selecionada = request.args.get('categoria')
    
    db = conectar()
    cursor = db.cursor(dictionary=True)
    
    if categoria_selecionada:
        query = "SELECT id, nome, preco, categoria, validade FROM produtos WHERE categoria = %s"
        params = (categoria_selecionada,)
    else:
        query = "SELECT id, nome, preco, categoria, validade FROM produtos"
        params = ()

    cursor.execute(query, params)
    lista = cursor.fetchall()
    db.close()
    
    for produto in lista:
        try:
            produto['preco'] = float(produto['preco'])
        except (ValueError, TypeError, Decimal):
            produto['preco'] = 0.0

    return render_template("produtos.html", produtos=lista, categoria_atual=categoria_selecionada)


@app.route("/carrinho")
def carrinho():
    if "usuario" not in session:
        return redirect(url_for("login"))
        
    itens_carrinho = session.get("carrinho", [])
    
    total_geral = calcular_total_carrinho(itens_carrinho) 
            
    return render_template("carrinho.html", itens=itens_carrinho, total_geral=total_geral)


@app.route("/carrinho/conteudo_ajax")
def carrinho_conteudo_ajax():
    itens_carrinho = session.get("carrinho", [])
    
    total_geral = calcular_total_carrinho(itens_carrinho)
    
    return render_template(
        "carrinho_sidebar.html", 
        itens=itens_carrinho, 
        total_geral=total_geral
    )


@app.route("/carrinho/adicionar/<int:id_produto>", methods=["POST"])
def adicionar_ao_carrinho(id_produto):
    if "carrinho" not in session:
        session["carrinho"] = []
    
    db = conectar()
    cursor = db.cursor(dictionary=True)
    
    cursor.execute("SELECT id, nome, preco, categoria, validade FROM produtos WHERE id = %s", (id_produto,)) 
    produto = cursor.fetchone()
    db.close()

    if produto:
        try:
            produto["preco"] = float(produto["preco"])
        except (ValueError, TypeError, Decimal):
            produto["preco"] = 0.0
            
        encontrado = False
        for item in session["carrinho"]:
            if item["id"] == id_produto:
                item["quantidade"] += 1
                encontrado = True
                break
        
        if not encontrado:
            produto["quantidade"] = 1
            session["carrinho"].append(produto)
        
        session.modified = True
        
        total_itens = sum(item.get('quantidade', 0) for item in session["carrinho"])
        
        return jsonify({
            'success': True, 
            'total_itens': total_itens
        })
        
    return jsonify({'success': False, 'message': 'Produto não encontrado'}), 404


@app.route("/checkout")
def checkout():
    if "usuario" not in session:
        return redirect(url_for("login"))

    itens_carrinho = session.get("carrinho", [])
    if not itens_carrinho:
        
        return redirect(url_for("carrinho")) 
        
    total_geral = calcular_total_carrinho(itens_carrinho) 

    
    return render_template("checkout.html", itens=itens_carrinho, total_geral=total_geral)


@app.route("/finalizar_compra", methods=["POST"])
def finalizar_compra():
    
    if "usuario" not in session:
        return redirect(url_for("login")) 
    
    itens_carrinho = session.get("carrinho", [])
    
    
    if not itens_carrinho:
        return redirect(url_for("produtos"))
        
    
    endereco = request.form['endereco_entrega']
    numero = request.form['numero_entrega']
    complemento = request.form.get('complemento', '') 
    forma_pagamento = request.form['forma_pagamento']

    total_geral = calcular_total_carrinho(itens_carrinho)
    
    try:
        cliente_id = session["usuario"]["id"] 
    except KeyError:
        return redirect(url_for("login")) 
    
    db = conectar()
    cursor = db.cursor()
    
    try:
        
        query_pedido = """
            INSERT INTO pedidos (cliente_id, data_pedido, valor_total, status, 
                                 endereco_entrega, numero_entrega, complemento, forma_pagamento)
            VALUES (%s, NOW(), %s, 'Pendente', %s, %s, %s, %s)
        """
        cursor.execute(query_pedido, (
            cliente_id, total_geral, endereco, numero, complemento, forma_pagamento
        ))
        id_novo_pedido = cursor.lastrowid
        
        
        query_item = """
            INSERT INTO itens_pedido (pedido_id, produto_id, quantidade, preco_unitario)
            VALUES (%s, %s, %s, %s)
        """
        
        for item in itens_carrinho:
            produto_id = item["id"]
            quantidade = item["quantidade"]

            preco_unitario = float(item["preco"])
            
            cursor.execute(query_item, (id_novo_pedido, produto_id, quantidade, preco_unitario))


        
        db.commit()
        session["carrinho"] = [] 
        session.modified = True
        
        return redirect(url_for("pedido_confirmado")) 

    except Exception as e:
        db.rollback() 
        print(f"Erro ao finalizar compra: {e}")
        return redirect(url_for("checkout"))
        
    finally:
        db.close()


@app.route("/pedido_confirmado")
def pedido_confirmado():
    if "usuario" not in session:
        return redirect(url_for("login"))
    
    return render_template("pedido_confirmado.html")


@app.route("/controlados")
def medicamentos_controlados():
    if "usuario" not in session:
        return redirect(url_for("login"))
    return render_template("medicamentos_controlados.html")


@app.route("/admin")
def admin():
    if "usuario" not in session or session["usuario"]["tipo"] != "admin":
        return redirect(url_for("login"))
    
    db = conectar()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT COUNT(*) as total FROM produtos")
    total_produtos = cursor.fetchone()['total']
    cursor.execute("SELECT COUNT(*) as total FROM usuarios WHERE tipo='usuario'")
    total_clientes = cursor.fetchone()['total']
    db.close()

    return render_template("admin.html", total_produtos=total_produtos, total_clientes=total_clientes)


@app.route("/novo-produto", methods=["GET", "POST"])
def novo_produto():
    if "usuario" not in session or session["usuario"]["tipo"] != "admin":
        return redirect(url_for("login"))

    if request.method == "POST":
        nome = request.form["nome"]
        preco = request.form["preco"]
        validade = request.form["validade"]
        categoria = request.form["categoria"]

        db = conectar()
        cursor = db.cursor()
        cursor.execute(
            "INSERT INTO produtos (nome, preco, validade, categoria) VALUES (%s, %s, %s, %s)",
            (nome, preco, validade, categoria)
        )
        db.commit()
        db.close()

        return redirect(url_for("admin"))

    return render_template("produto-novo.html") 


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

@app.route("/editar-produto/<int:id>", methods=["GET", "POST"])
def editar_produto(id):
    if "usuario" not in session or session["usuario"]["tipo"] != "admin":
        return redirect(url_for("login"))

    db = conectar()
    cursor = db.cursor(dictionary=True)

    if request.method == "POST":
        nome = request.form["nome"]
        preco = request.form["preco"]
        validade = request.form["validade"]
        categoria = request.form["categoria"]

        cursor.execute("""
            UPDATE produtos
            SET nome=%s, preco=%s, validade=%s, categoria=%s
            WHERE id=%s
        """, (nome, preco, validade, categoria, id))

        db.commit()
        db.close()

        return redirect(url_for("admin"))

    cursor.execute("SELECT * FROM produtos WHERE id=%s", (id,))
    produto = cursor.fetchone()
    db.close()

    return render_template("produto-editar.html", produto=produto)

@app.route("/excluir-produto/<int:id>", methods=["GET", "POST"])
def excluir_produto(id):
    if "usuario" not in session or session["usuario"]["tipo"] != "admin":
        return jsonify({'success': False, 'message': 'Apenas administradores podem excluir produtos'}), 401
    
    db = conectar()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute("DELETE FROM produtos WHERE id=%s", (id,))
    except Exception as e:
        db.rollback()
        return jsonify({'success': False, 'message': f'Erro ao excluir produto {id}. Motivo: {e}'}), 400

    db.commit()
    sucesso = cursor.rowcount == 1

    return jsonify({'success': sucesso, 'message': f'Produto {id} excluido com sucesso' if sucesso else f'Produto {id} não encontrado'}), 200 if sucesso else 400



if __name__ == '__main__':
    app.run(debug=True)