import hashlib
def seed(name,k,m,r,kind):
 key='|'.join(map(str,[731718,name,k,m,r,kind]))
 return int.from_bytes(hashlib.sha256(key.encode()).digest()[:6],'big')%2147483647
