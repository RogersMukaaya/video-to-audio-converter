import pika, json, tempfile, os, time
from bson.objectid import ObjectId
try:
  from moviepy.editor import VideoFileClip
except Exception:
  # fall back to direct module path for older moviepy packages in images
  from moviepy.video.io.VideoFileClip import VideoFileClip

def start(message, fs_videos, fs_mp3s, channel):
  message = json.loads(message)
  print(f"[CONVERTER] Processing message: {message}")

  # fetch video contents with retry (file may not be immediately available)
  video_fid = ObjectId(message["video_fid"])
  out = None
  max_retries = 5
  
  for attempt in range(max_retries):
    try:
      print(f"[CONVERTER] Attempting to fetch video file {video_fid} (attempt {attempt+1}/{max_retries})")
      out = fs_videos.get(video_fid)
      print(f"[CONVERTER] Successfully retrieved video file {video_fid}")
      break
    except Exception as e:
      print(f"[CONVERTER] Failed to retrieve video file: {str(e)}")
      if attempt < max_retries - 1:
        # File not yet available, wait and retry
        print(f"[CONVERTER] Waiting 2 seconds before retry...")
        time.sleep(2)
        continue
      else:
        # File not found after all retries
        return f"Video file {video_fid} not found in database"

  # create a temp video file that persists so moviepy can read it
  tf = tempfile.NamedTemporaryFile(delete=False)
  try:
    print(f"[CONVERTER] Writing video to temp file: {tf.name}")
    tf.write(out.read())
    tf.flush()
    tf.close()

    # create audio from temp video file
    print(f"[CONVERTER] Loading video clip from {tf.name}")
    clip = VideoFileClip(tf.name)
    audio = clip.audio

    # write audio to a temp mp3 file
    tf_path = os.path.join(tempfile.gettempdir(), f"{message['video_fid']}.mp3")
    print(f"[CONVERTER] Converting video to mp3: {tf_path}")
    audio.write_audiofile(tf_path)
    clip.close()

    # save file to mongo
    print(f"[CONVERTER] Saving mp3 file to MongoDB")
    with open(tf_path, "rb") as f:
      data = f.read()
      fid = fs_mp3s.put(data)
    print(f"[CONVERTER] MP3 file saved with ID: {fid}")

    os.remove(tf_path)
  finally:
    # ensure temp video file is removed
    try:
      os.remove(tf.name)
    except Exception:
      pass

  message["mp3_fid"] = str(fid)

  # Declare queue and publish with retry logic
  max_retries = 3
  for attempt in range(max_retries):
    try:
      # Ensure queue exists before publishing
      mp3_queue = os.environ.get("MP3_QUEUE")
      print(f"[CONVERTER] Publishing result to queue: {mp3_queue} (attempt {attempt+1})")
      channel.queue_declare(queue=mp3_queue, durable=True)
      
      channel.basic_publish(
        exchange="",
        routing_key=mp3_queue,
        body=json.dumps(message),
        properties=pika.BasicProperties(
          delivery_mode=2
        )
      )
      print(f"[CONVERTER] Result published successfully")
      return None  # Success
    except Exception as err:
      print(f"[CONVERTER] Failed to publish result (attempt {attempt+1}): {str(err)}")
      if attempt < max_retries - 1:
        continue
      else:
        fs_mp3s.delete(fid)
        return "failed to publish message"