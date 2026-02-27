import os, requests

def token(request):
  if not "Authorization" in request.headers:
    return None, ("Missing credentials", 401)
  
  auth_header = request.headers["Authorization"]

  if not auth_header:
    return None, ("Missing credentials", 401)
  
  # Extract token from "Bearer <token>" format
  parts = auth_header.split()
  if len(parts) != 2 or parts[0].lower() != "bearer":
    return None, ("Invalid authorization header", 401)
  
  token = parts[1]

  response = requests.post(
    f"http://{os.environ.get('AUTH_SVC_ADDRESS')}/validate",
    headers={"Authorization": f"Bearer {token}"}
  ) 

  if response.status_code == 200:
    return response.text, None
  else:
    return None, (response.text, response.status_code)