from datetime import datetime
from typing import AsyncIterator, Dict, List, Optional, Tuple

from redis.asyncio import Redis
from app.cache.client import create_redis_client
from app.core.config import get_settings

settings = get_settings()


class RedisEventStore:
    def __init__(self, redis: Redis):
        self.redis = redis

    async def publish_event(self, run_id: str, event_type: str, payload: Dict) -> str:
        event = {
            'run_id': run_id,
            'event_type': event_type,
            'timestamp': datetime.utcnow().isoformat(),
            'payload': payload,
        }
        # Redis Streams requires a '*' for auto-generated ID
        stream_key = f'agent:events:{run_id}'
        event_id = await self.redis.xadd(
            stream_key, event, '*'  # Auto-generate ID
        )
        return event_id

    async def subscribe(self, run_id: str, last_event_id: Optional[str] = None) -> AsyncIterator[Dict]:
        stream_key = f'agent:events:{run_id}'
        start_id = last_event_id or '0'
        while True:
            # Read events from start_id (inclusive) to +
            events = await self.redis.xrange(
                stream_key, start_id, '+', count=100
            )
            if not events:
                await asyncio.sleep(0.1)  # Avoid busy waiting
                continue
            for event_id, event_data in events:
                yield {
                    'id': event_id,
                    'run_id': run_id,
                    **event_data,
                }
                start_id = event_id  # Update for next iteration

    async def get_events(self, run_id: str, last_event_id: Optional[str] = None) -> List[Dict]:
        stream_key = f'agent:events:{run_id}'
        start_id = last_event_id or '0'
        events = await self.redis.xrange(
            stream_key, start_id, '+', count=100
        )
        return [
            {'id': eid, 'run_id': run_id, **data} for eid, data in events
        ]
