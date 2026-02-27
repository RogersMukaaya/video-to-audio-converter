import pika, json, traceback

def upload(f, fs, channel, access):
  try:
    # Read bytes from the incoming FileStorage and store with original filename --
    data = f.read()
    print(f"[GATEWAY] Read {len(data)} bytes from uploaded file")
    
    fid = fs.put(data, filename=getattr(f, "filename", None))
    print(f"[GATEWAY] File uploaded to GridFS with ID: {fid}")
  except Exception as err:
    print(f"[GATEWAY] File upload failed: {str(err)}")
    traceback.print_exc()
    return "Internal server error", 500

  message = {
    "video_fid": str(fid),
    "mp3_fid": None,
    "user_id": access["user_id"]
  }

  # Retry logic for publishing to RabbitMQ
  max_retries = 3
  for attempt in range(max_retries):
    try:
      print(f"[GATEWAY] Publishing message to RabbitMQ (attempt {attempt+1}): {message}")
      channel.basic_publish(
        exchange="",
        routing_key="video",
        body=json.dumps(message),
        properties=pika.BasicProperties(delivery_mode=pika.spec.PERSISTENT_DELIVERY_MODE)
      )
      print(f"[GATEWAY] Message published successfully")
      return None  # Success
    except Exception as err:
      print(f"[GATEWAY] Publish failed on attempt {attempt+1}: {str(err)}")
      traceback.print_exc()
      if attempt < max_retries - 1:
        # Retry on failure (channel might be stale)
        continue
      else:
        # Final attempt failed
        try:
          fs.delete(fid)
        except Exception:
          traceback.print_exc()
        return "Internal server error", 500

  return "Internal server error", 500

