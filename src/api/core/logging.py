import logging
import json
from datetime import datetime

class JSONFormatter(logging.Formatter):
    """Formateador JSON estructurado para logs productivos."""
    
    def format(self, record):
        log_obj = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "nivel": record.levelname,
            "logger": record.name,
            "mensaje": record.getMessage(),
            "municipio": getattr(record, "municipio", None),
            "task_id": getattr(record, "task_id", None),
            "request_id": getattr(record, "request_id", None)
        }
        
        # Limpiar Nulos
        log_obj = {k: v for k, v in log_obj.items() if v is not None}
        
        if record.exc_info:
            log_obj["excepcion"] = self.formatException(record.exc_info)
            
        return json.dumps(log_obj)

def setup_logging():
    """Configura logging centralizado en JSON."""
    root_logger = logging.getLogger()
    
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
        
    handler = logging.StreamHandler()
    handler.setFormatter(JSONFormatter())
    
    root_logger.addHandler(handler)
    root_logger.setLevel(logging.INFO)
    
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
