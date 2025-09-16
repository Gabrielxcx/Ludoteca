import json
import jwt
import datetime
from functools import wraps
from bottle import post, request, response, abort
from models.usuario import Usuario

# Em um ambiente de produção, esta chave deve ser carregada de uma variável de ambiente ou de um cofre de segredos.
SECRET_KEY = 'your-very-secret-key'
DATA_FILE = './data/usuarios.json'


def load_users():
    """Carrega os usuários do arquivo JSON."""
    try:
        with open(DATA_FILE, 'r') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []

def save_users(users):
    """Salva a lista de usuários no arquivo JSON."""
    with open(DATA_FILE, 'w') as f:
        json.dump(users, f, indent=4)


def login_required(role="regular"):
    """
    Decorador para proteger rotas que exigem autenticação via JWT.
    Verifica a presença e validade de um token JWT no cabeçalho 'Authorization'.
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            auth_header = request.headers.get('Authorization')
            if not auth_header or not auth_header.startswith('Bearer '):
                abort(401, 'Token de autorização ausente ou mal formatado. Use o formato "Bearer <token>".')

            token = auth_header.split(" ")[1]
            try:
                payload = jwt.decode(token, SECRET_KEY, algorithms=['HS256'])
            except jwt.ExpiredSignatureError:
                abort(401, 'Token expirado. Por favor, faça login novamente.')
            except jwt.InvalidTokenError:
                abort(401, 'Token inválido. Por favor, faça login novamente.')
            
            user_role = payload.get('role')
            if not user_role:
                abort(401, 'Token inválido: "role" não encontrada no payload.')

            if role == "admin" and user_role != "admin":
                abort(403, 'Acesso negado: Requer permissão de administrador.')

            request.user = payload
            
            return func(*args, **kwargs)
        return wrapper
    return decorator


@post('/usuarios')
def register_user():
    """
    Rota para cadastrar um novo usuário.
    POST /usuarios
    Body: {"nome": "...", "email": "...", "senha": "..."}
    """
    data = request.json
    if not all(k in data for k in ['nome', 'email', 'senha']):
        abort(400, 'Dados incompletos para cadastro.')

    users_data = load_users()
    if any(u['email'] == data['email'] for u in users_data):
        abort(409, 'Este email já está cadastrado.')

    novo_usuario = Usuario(
        nome=data['nome'],
        email=data['email'],
        senha=data['senha'],
        role=data.get('role', 'regular')
    )
    
    users_data.append(novo_usuario.to_dict(include_sensitive_data=True))
    save_users(users_data)
    
    response.status = 201
    return novo_usuario.to_dict()


@post('/login')
def login_user():
    """
    Rota para login. Gera um token JWT se as credenciais estiverem corretas.
    POST /login
    Body: {"email": "...", "senha": "..."}
    """
    data = request.json
    if not data or 'email' not in data or 'senha' not in data:
        abort(400, 'Email e senha são obrigatórios.')

    users_data = load_users()
    user_data = next((u for u in users_data if u['email'] == data['email']), None)

    if not user_data:
        abort(404, 'Usuário não encontrado.')

    usuario = Usuario.from_dict(user_data)
    
    if not usuario.check_senha(data['senha']):
        abort(401, 'Senha incorreta.')

    # Payload do token com ID do usuário, role e data de expiração
    payload = {
        'id': usuario.id,
        'role': usuario.role,
        'exp': datetime.datetime.utcnow() + datetime.timedelta(hours=1)  # Token expira em 1 hora
    }

    token = jwt.encode(payload, SECRET_KEY, algorithm='HS256')
    
    return {
        "message": "Login bem-sucedido!",
        "user": usuario.to_dict(),
        "token": token
    }