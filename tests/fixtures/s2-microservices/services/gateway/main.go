package main
import ("net/http"; "os"; "github.com/gin-gonic/gin")
func main() { r := gin.Default(); _ = os.Getenv("ORDERS_URL"); http.ListenAndServe(":8080", r) }
