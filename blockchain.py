from web3 import Web3
import json
import time
import logging
from config import MY_WALLET, USDT_CONTRACT, INFURA_URL

USDT_ABI = json.loads('[{"constant":true,"inputs":[{"name":"_owner","type":"address"}],"name":"balanceOf","outputs":[{"name":"balance","type":"uint256"}],"type":"function"},{"anonymous":false,"inputs":[{"indexed":true,"name":"from","type":"address"},{"indexed":true,"name":"to","type":"address"},{"name":"value","type":"uint256"}],"name":"Transfer","type":"event"}]')

# Danh sách RPC dự phòng (Public + Private)
RPCS = [
    INFURA_URL, # Sẽ ưu tiên cái này nếu anh dán Key vào config
    "https://eth.llamarpc.com",
    "https://cloudflare-eth.com",
    "https://eth-mainnet.public.blastapi.io"
]

def get_w3():
    for rpc in RPCS:
        if not rpc: continue
        try:
            w3 = Web3(Web3.HTTPProvider(rpc, request_kwargs={'timeout': 10}))
            if w3.is_connected():
                return w3
        except: continue
    return None

def check_payment(target_amount):
    w3 = get_w3()
    if not w3:
        logging.error("Tất cả cổng Blockchain đều lỗi.")
        return None
        
    try:
        contract = w3.eth.contract(address=Web3.to_checksum_address(USDT_CONTRACT), abi=USDT_ABI)
        my_addr = Web3.to_checksum_address(MY_WALLET)
        
        # Quét 50 block (~10 phút) để tăng tốc độ
        latest_block = w3.eth.block_number
        start_block = latest_block - 50
        
        # Lấy sự kiện Transfer
        logs = contract.events.Transfer().get_logs(
            from_block=start_block,
            to_block=latest_block,
            argument_filters={'to': my_addr}
        )
        
        for log in logs:
            value = log['args']['value'] / 10**6 # USDT dùng 6 decimal
            tx_hash = log['transactionHash'].hex()
            
            # Kiểm tra số tiền khớp (cho phép sai số cực nhỏ do float)
            if abs(value - target_amount) < 0.000001:
                return tx_hash
    except Exception as e:
        logging.error(f"Lỗi quét Blockchain: {e}")
            
    return None
