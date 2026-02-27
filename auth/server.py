import jwt, datetime, os
from flask import Flask, request
from flask_mysqldb import MySQL

server = Flask(__name__)
mysql = MySQL(server)

server.config["MYSQL_HOST"] = os.environ.get("MYSQL_HOST")
server.config["MYSQL_USER"] = os.environ.get("MYSQL_USER")
server.config["MYSQL_PASSWORD"] = os.environ.get("MYSQL_PASSWORD")
server.config["MYSQL_DB"] = os.environ.get("MYSQL_DB")
server.config["MYSQL_PORT"] = int(os.environ.get("MYSQL_PORT"))

@server.route("/login", methods=["POST"])
def login():
  auth = request.authorization
  if not auth:
    return {"message": "Missing credentials"}, 401

  username = auth.username
  password = auth.password

  cursor = mysql.connection.cursor()
  # Try to select id and is_admin. If column doesn't exist, fall back to selecting id only.
  try:
    cursor.execute("SELECT id, is_admin FROM users WHERE email=%s AND password=%s", (username, password))
    user = cursor.fetchone()
    cursor.close()

    if user:
      token = jwt.encode({
        "user_id": user[0],
        "admin": bool(user[1]),
        "exp": datetime.datetime.utcnow() + datetime.timedelta(hours=1)
      }, os.environ.get("JWT_SECRET"), algorithm="HS256")
      return {"token": token}, 200
    else:
      return {"message": "Invalid credentials"}, 401
  except Exception as e:
    # If the DB doesn't have is_admin column, fall back to returning a token without admin claim
    err_msg = str(e)
    if "is_admin" in err_msg or "Unknown column" in err_msg:
      cursor.execute("SELECT id FROM users WHERE email=%s AND password=%s", (username, password))
      user = cursor.fetchone()
      cursor.close()
      if user:
        token = jwt.encode({
          "user_id": user[0],
          # No admin claim when column missing
          "exp": datetime.datetime.utcnow() + datetime.timedelta(hours=1)
        }, os.environ.get("JWT_SECRET"), algorithm="HS256")
        return {"token": token}, 200
      else:
        return {"message": "Invalid credentials"}, 401
    # unknown error -> bubble up
    raise

@server.route("/validate", methods=["POST"])
def validate():
  auth_header = request.headers.get("Authorization")
  if not auth_header:
    return {"message": "Missing token"}, 401

  # Extract token from "Bearer <token>" format
  parts = auth_header.split()
  if len(parts) != 2 or parts[0].lower() != "bearer":
    return {"message": "Invalid authorization header"}, 401
  
  token = parts[1]

  try:
    decoded = jwt.decode(token, os.environ.get("JWT_SECRET"), algorithms=["HS256"])
    return {"user_id": decoded["user_id"], "admin": decoded.get("admin", False)}, 200
  except jwt.ExpiredSignatureError:
    return {"message": "Token expired"}, 401
  except jwt.InvalidTokenError:
    return {"message": "Invalid token"}, 401

if __name__ == "__main__":
  server.run(host="0.0.0.0", port=5000, debug=True)