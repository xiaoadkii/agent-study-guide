from fastapi import FastAPI, Query,Path
from enum import StrEnum
from pydantic import BaseModel, AfterValidator
from typing import Annotated
import random

app = FastAPI()

class ModelName(StrEnum):
    alexnet = "alexnet"
    resnet = "resnet"
    lenet = "lenet"

class Item(BaseModel):
    name: str
    description: str | None = None
    price: float
    tax: float | None = None

fake_items_db = [{"item_name": "Foo"}, {"item_name": "Bar"}, {"item_name": "Baz"}]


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

@app.get("/query")
async def query(skip: int = 0, limit: int = 10):
    return fake_items_db[skip: skip+limit]

#可选参数，q传值就有，不传就默认为None
@app.get("/items3/{item_id}")
async def read_item(item_id: str, q: str | None = None):
    if q:
        return {"item_id": item_id, "q": q}
    return {"item_id": item_id}

#bool型的参数1、true、on、yes都是true
@app.get("/items2/{item_id}")
async def read_item(item_id: str, q: str | None = None, short: bool = False):
    item = {"item_id": item_id}
    if q:
        item.update({"q": q})
    if not short:
        item.update(
            {"description": "This is an amazing item that has a long description"}
        )
    return item

#两个参数必须传参
@app.get("/read_user_item/{item_id}")
async def read_user_item(item_id: str, needy: str):
    item = {"item_id": item_id, "needy": needy}
    return item

@app.post("/read_item_body")
async def read_item(item: Item):
    print(item.name)
    return item
#model_dump() 是 Pydantic 的 BaseModel 提供的一个核心序列化方法。你可以把它理解为“把模型实例转换成一个 Python 字典”的标准方式。
#dict(model)：只会转换最外层的字段。如果字段的值本身是另一个 Pydantic 模型，这个嵌套模型在结果字典里仍然是模型对象，而不会变成字典。
#model_dump()：会递归地将所有嵌套的子模型也转换成字典。
@app.post("/items_body/")
async def create_item(item: Item):
    item_dict = item.model_dump()
    if item.tax is not None:
        price_with_tax = item.price + item.tax
        item_dict.update({"price_with_tax": price_with_tax})
    return item_dict

#同时使用path param和request body,
@app.put("/items5/{item_id}")
async def update_item(item_id: int, item: Item):
    return {"item_id": item_id, **item.model_dump()}

@app.put("/update_items/{item_id}")
async def update_item(item_id: int, item:Item, q: str | None = None):
    result = {"item_id": item_id, **item.model_dump()}
    if q:
        result.update({"q": q})
    return result

# q: str | None = None 等同于 q: Annotated[str | None] = None
# Query: 校验相关
@app.get("/items6/")
async def read_items6(q: Annotated[str | None, Query(max_length=50)] = None):
    results = {"items": [{"item_id": "Foo"}, {"item_id": "Bar"}]}
    if q:
        results.update({"q": q})
    return results

# 声明参数可能出现多次
# http://localhost:8000/items7/?q=foo&q=bar
# 加默认值：q: Annotated[list[str], Query()] = ["foo", "bar"]
@app.get("/items7/")
async def read_items7(q: Annotated[list[str] | None, Query()] = None):
    query_items = {"q": q}
    return query_items

data = {
    "isbn-9781529046137": "The Hitchhiker's Guide to the Galaxy",
    "imdb-tt0371724": "The Hitchhiker's Guide to the Galaxy",
    "isbn-9781439512982": "Isaac Asimov: The Complete Stories, Vol. 2",
}


def check_valid_id(id: str):
    if not id.startswith(("isbn-", "imdb-")):
        raise ValueError('Invalid ID format, it must start with "isbn-" or "imdb-"')
    return id

# 参数复杂校验
@app.get("/items8/")
async def read_items8(
    id: Annotated[str | None, AfterValidator(check_valid_id)] = None,
):
    if id:
        item = data.get(id)
    else:
        id, item = random.choice(list(data.items()))
    return {"id": id, "name": item}

@app.put("/items90/{item_id}")
async def update_item(
    item_id: Annotated[int, Path(title="The ID of the item to get", ge=0, le=1000)],
    q: str | None = None,
    item: Item | None = None,
):
    results = {"item_id": item_id}
    if q:
        results.update({"q": q})
    if item:
        results.update({"item": item})
    return results