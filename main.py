from fastapi import FastAPI
from enum import StrEnum

app = FastAPI()

class ModelName(StrEnum):
    alexnet = "alexnet"
    resnet = "resnet"
    lenet = "lenet"

@app.get("/")
async def root():
    return {"message": "Hello World"}

@app.get("/items/me")
async def read_item(item_id):
    return {"item_id": item_id}

@app.get("/items/{item_id}")
async def read_item(item_id: int):
    return {"item_id": item_id}

@app.get("/users")
async def read_users():
    return ["Rick", "Morty"]


@app.get("/users")
async def read_users2():
    return ["Bean", "Elfo"]

@app.get("/model/{module_name}")
async def get_module(module_name: ModelName):
    if module_name is ModelName.alexnet:
        return {"model_name": module_name, "message": "Deep Learning FTW!"}
    
    if module_name.value =='lenet':
        return {"model_name": module_name, "message": "LeCNN all the images"}

    return {"model_name": module_name, "message": "Have some residuals"}

# 路径参数中包含文件路径时要声明成path
@app.get("/files/{file_path:path}")
async def read_file(file_path: str):
    return {"file_path": file_path}