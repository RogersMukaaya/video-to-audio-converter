import pika, sys, os, time
from pymongo import MongoClient
import gridfs
from convert import to_mp3

def main():
  client = MongoClient("mongodb", 27017)
  db_videos = client.videos
  db_mp3s = client.mp3s

  # gridfs
  fs_videos = gridfs.GridFS(db_videos)
  fs_mp3s = gridfs.GridFS(db_mp3s)

  # rabbitmq connection
  connection = pika.BlockingConnection(
    pika.ConnectionParameters(host="rabbitmq")
  )
  channel = connection.channel()

  # Declare queues with durable flag to survive broker restarts
  video_queue = os.environ.get("VIDEO_QUEUE")
  channel.queue_declare(queue=video_queue, durable=True)

  def callback(ch, method, properties, body):
    print(f"[CONSUMER] Received message from queue")
    err = to_mp3.start(body, fs_videos, fs_mp3s, ch)
    if err:
      # Requeue message so it retries
      print(f"[CONSUMER] Error processing message: {err}. Requeuing...")
      ch.basic_nack(delivery_tag=method.delivery_tag, requeue=True)
    else:
      print(f"[CONSUMER] Message processed successfully")
      ch.basic_ack(delivery_tag=method.delivery_tag)

  channel.basic_consume(
    queue=video_queue, on_message_callback=callback
  )

  print("Waiting for messages. To exit press CTRL + C")

  channel.start_consuming()

if __name__ == "__main__":
  try:
    main()
  except KeyboardInterrupt:
    print("Interrupted")
    try:
      sys.exit(0)
    except SystemExit:
      os._exit(0)