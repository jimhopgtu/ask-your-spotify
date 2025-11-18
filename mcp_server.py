# import os
# os._exit(0)   # ← force-kill any lingering DuckDB process (only needed once)


# mcp_server.py — Fixed for zero hallucinations (Nov 2025)
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import duckdb
import json

app = FastAPI(title="Spotify MCP Server")

# Load dataset (same as before, but with explicit column aliases for sanity)
con = duckdb.connect(database=':memory:')
con.execute("""
    CREATE OR REPLACE TABLE Spotify_tracks AS
    SELECT 
        track_name AS title,          -- Alias for LLM-friendliness
        artists AS artist,            -- Alias: singular "artist" 
        track_genre AS genre,         -- Alias: "genre" instead of "track_genre"
        popularity,
        duration_ms / 1000.0 AS duration_min,
        explicit,
        danceability,
        energy,
        valence,
        tempo,
        loudness,
        mode,
        speechiness,
        acousticness,
        instrumentalness,
        liveness,
        time_signature
    FROM read_csv_auto(
        'https://huggingface.co/datasets/maharshipandya/spotify-tracks-dataset/resolve/main/dataset.csv',
        header=true,
        auto_detect=true
    )
""")

print("Spotify dataset loaded — 114K tracks, aliased columns for LLM ease")

class ToolRequest(BaseModel):
    query: str

@app.post("/run_sql_query")
async def run_sql_query(request: ToolRequest):
    try:
        if not request.query.strip().upper().startswith("SELECT"):
            raise ValueError("Only SELECT queries allowed")
        result = con.execute(request.query).fetchdf()
        return {"result": result.to_json(orient="records")}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/.well-known/mcp.json")
async def mcp_descriptor():
    return {
        "name": "spotify_demo",
        "tools": [
            {
                "name": "run_sql_query",
                "description": "EXECUTE SQL ON THE TABLE NAMED 'Spotify_tracks' ONLY. NEVER use tracks, tracks_table, or any other name. The one and only table is called 'tracks'. Columns available: title, artist, genre, popularity, danceability, energy, valence, tempo, duration_min, explicit, loudness, acousticness, instrumentalness, liveness. Examples that WILL work: SELECT title, artist, valence FROM tracks WHERE genre='pop' ORDER BY valence DESC LIMIT 10",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "SQL SELECT query that MUST use table name 'Spotify_tracks'"
                        }
                    },
                    "required": ["query"]
                }
            }
        ]
    }