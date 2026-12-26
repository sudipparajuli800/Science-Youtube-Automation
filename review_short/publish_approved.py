"""Validate a reviewed MP4, then optionally release it to Daily Deep Space."""
import argparse
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import subprocess

CHANNEL_ID = 'UCnV-gEvebAGFEwQAQkch2YQ'
CHANNEL = 'Daily Deep Space'


def validate(directory, approved_digest):
    if not re.fullmatch(r'[a-fA-F0-9]{64}', approved_digest):
        raise ValueError('Provide the 64-character SHA-256 from the reviewed render')
    video = directory / 'short.mp4'
    with video.open('rb') as media:
        digest = hashlib.file_digest(media, 'sha256').hexdigest()
    if not hmac.compare_digest(digest, approved_digest.lower()):
        raise ValueError('The downloaded MP4 differs from the approved review file')
    episode = json.loads((directory / 'episode.json').read_text(encoding='utf-8-sig'))
    if episode.get('channel') != CHANNEL:
        raise ValueError('This artifact belongs to a different channel')
    if not 1 <= len(episode.get('title', '')) <= 100 or not episode.get('description'):
        raise ValueError('The artifact needs a reviewed title and description')
    detail = subprocess.check_output([
        'ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(video),
    ], text=True)
    media = json.loads(detail)
    pictures = [stream for stream in media['streams'] if stream['codec_type'] == 'video']
    if len(pictures) != 1 or (pictures[0]['width'], pictures[0]['height']) != (720, 1280):
        raise ValueError('Expected one 720×1280 video stream')
    if not any(stream['codec_type'] == 'audio' for stream in media['streams']):
        raise ValueError('The Short is missing its audio stream')
    if not 0 < float(media['format']['duration']) <= 60:
        raise ValueError('The reviewed Short must be 60 seconds or shorter')
    subprocess.run(['ffmpeg', '-v', 'error', '-xerror', '-i', str(video), '-f', 'null', '-'],
                   check=True, timeout=120)
    return video, episode, digest


def confirm_public(service, video_id):
    items = service.videos().list(part='snippet,status', id=video_id).execute()['items']
    if not items or items[0]['snippet']['channelId'] != CHANNEL_ID:
        raise RuntimeError(f'YouTube did not confirm the destination for video {video_id}')
    privacy = items[0]['status']['privacyStatus']
    if privacy != 'public':
        raise RuntimeError(f'YouTube video {video_id} is {privacy}')
    return video_id


def publish(video, episode, digest):
    from automation.youtube.auth import YouTubeAuth
    from automation.youtube.uploader import YouTubeUploader

    credential = os.environ.get('YOUTUBE_TOKEN_BASE64')
    if not credential:
        raise RuntimeError('The Daily Deep Space YouTube credential is missing')
    service = YouTubeAuth.get_service(credential)
    channels = service.channels().list(part='id,contentDetails', mine=True).execute()['items']
    if len(channels) != 1 or channels[0]['id'] != CHANNEL_ID:
        raise RuntimeError('The credential does not resolve to Daily Deep Space')

    if published := episode.get('published_video_id'):
        return confirm_public(service, published)

    marker = f'Daily Deep Space render: {digest}'
    uploads = channels[0]['contentDetails']['relatedPlaylists']['uploads']
    recent = service.playlistItems().list(part='snippet,contentDetails',
                                          playlistId=uploads, maxResults=50).execute()['items']
    existing = next((item['contentDetails']['videoId'] for item in recent
                     if marker in item['snippet'].get('description', '')), None)
    if existing:
        return confirm_public(service, existing)

    sources = '\n'.join(episode.get('sources', []))
    description = f"{episode['description']}\n\nSources\n{sources}\n\n#SpaceScience #Shorts\n\n{marker}"
    if len(description) > 4900:
        raise ValueError('The reviewed publication description exceeds the upload limit')
    video_id = YouTubeUploader(service).upload_video(str(video), episode['title'], description,
                                                     ['Shorts', 'Space Science', 'Astronomy'],
                                                     category_id='28')
    if not video_id:
        raise RuntimeError('YouTube returned no video ID')
    return confirm_public(service, video_id)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('artifact', type=Path)
    parser.add_argument('--sha256', required=True)
    parser.add_argument('--publish', action='store_true')
    parser.add_argument('--receipt', type=Path, default=Path('publication.json'))
    args = parser.parse_args()
    video, episode, digest = validate(args.artifact, args.sha256)
    print(f"Verified {episode['title']} ({digest})")
    if args.publish:
        video_id = publish(video, episode, digest)
        receipt = {
            'observed_at': datetime.now(timezone.utc).isoformat(),
            'channel': CHANNEL,
            'video_id': video_id,
            'short_url': f'https://www.youtube.com/shorts/{video_id}',
            'studio_url': f'https://studio.youtube.com/video/{video_id}/analytics/hub_overview',
            'views': None,
            'audience_retention_status': 'Awaiting first Studio check',
        }
        args.receipt.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
        print(receipt['short_url'])


if __name__ == '__main__':
    main()
