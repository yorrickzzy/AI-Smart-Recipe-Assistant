import os
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import alibabacloud_oss_v2 as oss
from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field


router = APIRouter(prefix="/oss", tags=["oss"])

load_dotenv()


class PresignRequest(BaseModel):
    filename: str = Field(..., min_length=1)


class PresignResponse(BaseModel):
    uploadUrl: str
    accessUrl: str
    publicUrl: str
    contentType: str
    objectKey: str
    expiresIn: int


CONTENT_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
}


def get_content_type(filename: str) -> str:
    return CONTENT_TYPES.get(Path(filename).suffix.lower(), "application/octet-stream")


def get_oss_client() -> oss.Client:
    region = os.getenv("OSS_REGION")
    if not region:
        raise HTTPException(status_code=500, detail="Missing OSS_REGION in .env")

    credentials_provider = oss.credentials.EnvironmentVariableCredentialsProvider()
    cfg = oss.config.load_default()
    cfg.credentials_provider = credentials_provider
    cfg.region = region
    return oss.Client(cfg)


@router.post("/presign", response_model=PresignResponse)
def create_presigned_upload_url(payload: PresignRequest) -> PresignResponse:
    bucket = os.getenv("OSS_BUCKET")
    endpoint = os.getenv("OSS_ENDPOINT")
    if not bucket:
        raise HTTPException(status_code=500, detail="Missing OSS_BUCKET in .env")
    if not endpoint:
        raise HTTPException(status_code=500, detail="Missing OSS_ENDPOINT in .env")

    content_type = get_content_type(payload.filename)
    suffix = Path(payload.filename).suffix.lower() or ".jpg"
    object_key = f"recipe-images/{uuid4().hex}{suffix}"
    expires_in = 3600

    client = get_oss_client()
    upload_result = client.presign(
        oss.PutObjectRequest(
            bucket=bucket,
            key=object_key,
            content_type=content_type,
        ),
        expires=timedelta(seconds=expires_in),
    )
    access_result = client.presign(
        oss.GetObjectRequest(
            bucket=bucket,
            key=object_key,
        ),
        expires=timedelta(seconds=expires_in),
    )

    return PresignResponse(
        uploadUrl=upload_result.url.strip("'"),
        accessUrl=access_result.url.strip("'"),
        publicUrl=f"https://{bucket}.{endpoint}/{object_key}",
        contentType=content_type,
        objectKey=object_key,
        expiresIn=expires_in,
    )
