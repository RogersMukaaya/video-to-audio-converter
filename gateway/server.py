import os, gridfs, pika, json
from flask import Flask, request
from flask_pymongo import PyMongo
from auth import validate
from auth_svc import access
from storage import util

server = Flask(__name__)
# Allow overriding via environment (populated from ConfigMap in cluster)
server.config["MONGO_URI"] = os.environ.get("MONGO_URI", "mongodb://host.minikube.internal:27017/videos")
server.config['MAX_CONTENT_LENGTH'] = 500 * 1024 * 1024  # 500MB

mongo = PyMongo(server)

fs = gridfs.GridFS(mongo.db)

connection = None
channel = None

def get_channel(max_retries=3):
  """Get a valid RabbitMQ channel, reconnecting if necessary"""
  global connection, channel
  
  for attempt in range(max_retries):
    try:
      # Check if connection exists and is open
      if connection is not None and not connection.is_closed:
        return channel
    except:
      pass
    
    # Connection is closed or doesn't exist, reconnect
    try:
      if connection is not None:
        try:
          connection.close()
        except:
          pass
      
      connection = pika.BlockingConnection(pika.ConnectionParameters("rabbitmq"))
      channel = connection.channel()
      return channel
    except Exception as e:
      if attempt < max_retries - 1:
        continue
      raise Exception(f"Failed to connect to RabbitMQ after {max_retries} attempts: {str(e)}")

@server.route("/login", methods=["POST"])
def login():
  token, err = access.login(request)

  if err:
    return err
  else:
    return token
  
@server.route("/upload", methods=["POST"])
def upload():
  access, err = validate.token(request)

  if err:
    return err

  access = json.loads(access)

  if access["admin"]:
    if len(request.files) > 1 or len(request.files) < 1:
      return "Only one file can be uploaded at a time", 400
    
    try:
      ch = get_channel()
    except Exception as e:
      return f"Service temporarily unavailable: {str(e)}", 503
    
    for _, f in request.files.items():
      err = util.upload(f, fs, ch, access)

      if err:
        return err
      
    return "File uploaded successfully", 200
  else:
    return "Unauthorized", 401
  
@server.route("/download/<file_id>", methods=["GET"])
def download(file_id):
  access, err = validate.token(request)

  if err:
    return err

  access = json.loads(access)

  if access["admin"] or access["user"]:
    file, err = util.download(file_id, fs, access)

    if err:
      return err
    else:
      return file
  else:
    return "Unauthorized", 401
  
if __name__ == "__main__":
  server.run(host="0.0.0.0", port=8080, debug=True)